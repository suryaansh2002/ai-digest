-- Tic-tac-toe (issue #18, migration 0018): turn order, move validation, win, draw, coins and expiry.
\set ON_ERROR_STOP on
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-0000000000a3', 't1@x', '{"display_name":"T1"}'),
  ('00000000-0000-0000-0000-0000000000b3', 't2@x', '{"display_name":"T2"}'),
  ('00000000-0000-0000-0000-0000000000c3', 't3@x', '{"display_name":"T3"}');
insert into rooms (id, name, invite_code, timezone, coins, created_by)
  values ('00000000-0000-0000-0000-0000000000e3', 'T', 'TTTTTT', 'UTC', 100, '00000000-0000-0000-0000-0000000000a3');
insert into room_members (room_id, user_id) values
  ('00000000-0000-0000-0000-0000000000e3', '00000000-0000-0000-0000-0000000000a3'),
  ('00000000-0000-0000-0000-0000000000e3', '00000000-0000-0000-0000-0000000000b3');

create function pg_temp.as_u(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000' || u, false); end $$;
create function pg_temp.coins() returns int language sql as $$ select coins from rooms where id = '00000000-0000-0000-0000-0000000000e3' $$;
-- Plays a list of cells alternately, X (the starter, a3) first, and returns the final round.
create function pg_temp.play(p_session uuid, p_cells int[]) returns public.game_sessions language plpgsql as $$
declare i int; r public.game_sessions;
begin
  for i in 1..array_length(p_cells, 1) loop
    perform pg_temp.as_u(case when i % 2 = 1 then 'a3' else 'b3' end);
    r := public.ttt_move(p_session, p_cells[i]);
  end loop;
  return r;
end $$;
create temp table ctx (k text primary key, v text);
grant all on ctx to authenticated;

set role authenticated;
select pg_temp.as_u('a3');
insert into ctx select 'r1', (public.start_game('00000000-0000-0000-0000-0000000000e3', 'tictactoe')).id::text;
do $$ declare s public.game_sessions; begin
  select * into s from game_sessions where id = (select v::uuid from ctx where k = 'r1');
  assert s.turn_user = '00000000-0000-0000-0000-0000000000a3', 'the starter moves first';
  assert s.status = 'active';
end $$;

-- ---- validation: not your turn, bad cells, taken cells, outsiders, wrong game
select pg_temp.as_u('b3');
do $$ begin
  begin perform public.ttt_move((select v::uuid from ctx where k = 'r1'), 4); raise exception 'moved out of turn';
  exception when others then if sqlerrm <> 'not your turn' then raise; end if; end;
end $$;
select pg_temp.as_u('a3');
do $$ begin
  begin perform public.ttt_move((select v::uuid from ctx where k = 'r1'), 9); raise exception 'accepted cell 9';
  exception when others then if sqlerrm <> 'invalid cell' then raise; end if; end;
  begin perform public.ttt_move((select v::uuid from ctx where k = 'r1'), -1); raise exception 'accepted cell -1';
  exception when others then if sqlerrm <> 'invalid cell' then raise; end if; end;
  begin perform public.ttt_move((select v::uuid from ctx where k = 'r1'), null); raise exception 'accepted a null cell';
  exception when others then if sqlerrm <> 'invalid cell' then raise; end if; end;
  begin perform public.ttt_move('00000000-0000-0000-0000-00000000dead', 0); raise exception 'moved in a missing round';
  exception when others then if sqlerrm <> 'round not found' then raise; end if; end;
end $$;
select pg_temp.as_u('c3');
do $$ begin
  begin perform public.ttt_move((select v::uuid from ctx where k = 'r1'), 0); raise exception 'an outsider moved';
  exception when others then if sqlerrm <> 'not a member' then raise; end if; end;
  assert (select count(*) from game_sessions) = 0, 'an outsider can see the round';
end $$;

-- ---- a move passes the turn, marks the cell, and a taken cell is refused
select pg_temp.as_u('a3');
select public.ttt_move((select v::uuid from ctx where k = 'r1'), 4);
do $$ declare s public.game_sessions; begin
  select * into s from game_sessions where id = (select v::uuid from ctx where k = 'r1');
  assert s.turn_user = '00000000-0000-0000-0000-0000000000b3', 'the turn passes';
  assert s.state -> 'cells' ->> 4 = 'X' and s.state ->> 'last' = '4';
  assert s.state -> 'cells' ->> 0 = '', 'other cells stay empty';
end $$;
select pg_temp.as_u('b3');
do $$ begin
  begin perform public.ttt_move((select v::uuid from ctx where k = 'r1'), 4); raise exception 'took a taken cell';
  exception when others then if sqlerrm <> 'cell taken' then raise; end if; end;
end $$;
select public.ttt_move((select v::uuid from ctx where k = 'r1'), 0);
do $$ declare s public.game_sessions; begin
  select * into s from game_sessions where id = (select v::uuid from ctx where k = 'r1');
  assert s.state -> 'cells' ->> 0 = 'O', 'the second player is O';
end $$;

-- ---- a win: X takes 4, 2, 6 (the anti-diagonal 2-4-6). Coins go to the house once per player, flat.
select pg_temp.as_u('a3');
do $$ declare before int := pg_temp.coins(); s public.game_sessions; begin
  perform public.ttt_move((select v::uuid from ctx where k = 'r1'), 2);   -- a3: X on 4 and 2
  perform pg_temp.as_u('b3');
  perform public.ttt_move((select v::uuid from ctx where k = 'r1'), 1);   -- b3: O on 0 and 1, threatens 0-1-2? (2 is X)
  perform pg_temp.as_u('a3');
  s := public.ttt_move((select v::uuid from ctx where k = 'r1'), 6);     -- a3 completes 2-4-6
  assert s.status = 'finished' and s.winner = '00000000-0000-0000-0000-0000000000a3', 'X wins on 2-4-6';
  assert s.turn_user is null, 'no one is to move once it is over';
  assert (s.state -> 'line') = '[2,4,6]'::jsonb, 'the winning line is recorded';
  assert pg_temp.coins() = before + 10, 'both players are paid the flat reward';
  begin perform public.ttt_move(s.id, 8); raise exception 'moved after the end';
  exception when others then if sqlerrm <> 'this round is over' then raise; end if; end;
end $$;

-- ---- every winning line wins, for either player, and nothing else does
reset role;
update game_rewards set coins = 0; -- do not let the daily cap hide anything below
set role authenticated;
do $$ declare lines int[] := array[array[0,1,2], array[3,4,5], array[6,7,8], array[0,3,6], array[1,4,7], array[2,5,8], array[0,4,8], array[2,4,6]];
  l int[]; fillers int[]; r public.game_sessions; sid uuid; begin
  foreach l slice 1 in array lines loop
    -- X plays the line; O plays three cells outside it that do not themselves make a line.
    perform pg_temp.as_u('a3');
    sid := (public.start_game('00000000-0000-0000-0000-0000000000e3', 'tictactoe')).id;
    fillers := array(select c from generate_series(0, 8) c where c <> all (l) order by (c * 7 + l[1]) % 9 limit 2);
    r := pg_temp.play(sid, array[l[1], fillers[1], l[2], fillers[2], l[3]]);
    assert r.status = 'finished' and r.winner = '00000000-0000-0000-0000-0000000000a3' and (r.state -> 'line') = to_jsonb(l),
      'X should win on ' || l::text;
  end loop;
end $$;

-- ---- O can win too (the partner), and a draw has no winner but still pays
do $$ declare r public.game_sessions; sid uuid; before int; begin
  perform pg_temp.as_u('a3');
  sid := (public.start_game('00000000-0000-0000-0000-0000000000e3', 'tictactoe')).id;
  -- X: 0, 1, 5   O: 3, 4, 5? (5 taken) use O: 3,4,5 => X avoids 5: X 0,1,8 ; O 3,4,5 (O wins on the middle row)
  r := pg_temp.play(sid, array[0, 3, 1, 4, 8, 5]);
  assert r.status = 'finished' and r.winner = '00000000-0000-0000-0000-0000000000b3', 'the second player can win';
  assert (r.state ->> 'last_by')::uuid = '00000000-0000-0000-0000-0000000000b3';
end $$;
reset role;
update game_rewards set coins = 0;
set role authenticated;
do $$ declare r public.game_sessions; sid uuid; before int; begin
  perform pg_temp.as_u('a3');
  sid := (public.start_game('00000000-0000-0000-0000-0000000000e3', 'tictactoe')).id;
  before := pg_temp.coins();
  -- X O X / X O O / O X X  is a draw
  r := pg_temp.play(sid, array[0, 1, 2, 4, 3, 5, 7, 6, 8]);
  assert r.status = 'finished' and r.winner is null and r.turn_user is null, 'a full board with no line is a draw';
  assert pg_temp.coins() = before + 10, 'a draw pays too';
end $$;

-- ---- the daily cap holds: 20 coins each, however many games
reset role;
update game_rewards set coins = 18;
set role authenticated;
do $$ declare sid uuid; before int; begin
  perform pg_temp.as_u('a3');
  sid := (public.start_game('00000000-0000-0000-0000-0000000000e3', 'tictactoe')).id;
  before := pg_temp.coins();
  perform pg_temp.play(sid, array[0, 3, 1, 4, 2]);
  assert pg_temp.coins() = before + 4, 'each player has only 2 coins of cap left: 2 + 2';
  assert (select max(coins) from game_rewards) = 20, 'nobody passes the cap';
end $$;

-- ---- clients cannot write the board directly, and a score game's function refuses a turn game
do $$ begin
  begin update game_sessions set state = '{}'::jsonb; raise exception 'edited the board directly';
  exception when insufficient_privilege then null; end;
  begin perform public.submit_score((select id from game_sessions where game_key = 'tictactoe' limit 1), 1); raise exception 'scored a turn game';
  exception when others then if sqlerrm not in ('this game does not take scores', 'this round is over') then raise; end if; end;
end $$;

-- ---- an expired round cannot be played, and starting the game replaces it
reset role;
update game_sessions set status = 'finished' where game_key = 'tictactoe' and status = 'active';
set role authenticated;
select pg_temp.as_u('a3');
insert into ctx select 'old', (public.start_game('00000000-0000-0000-0000-0000000000e3', 'tictactoe')).id::text;
reset role;
update game_sessions set expires_at = now() - interval '1 minute' where id = (select v::uuid from ctx where k = 'old');
set role authenticated;
select pg_temp.as_u('a3');
do $$ begin
  begin perform public.ttt_move((select v::uuid from ctx where k = 'old'), 0); raise exception 'moved in an expired round';
  exception when others then if sqlerrm <> 'this round has expired' then raise; end if; end;
  assert (public.start_game('00000000-0000-0000-0000-0000000000e3', 'tictactoe')).id <> (select v::uuid from ctx where k = 'old'), 'a fresh round replaces it';
end $$;
reset role;
\echo TIC-TAC-TOE TESTS PASSED
