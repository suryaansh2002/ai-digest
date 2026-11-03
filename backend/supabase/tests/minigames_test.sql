-- Mini-game framework (issue #8): access, rounds, scoring, the capped reward and the server-only writes.
\set ON_ERROR_STOP on
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-0000000000a7', 'ga@x', '{"display_name":"GA"}'),
  ('00000000-0000-0000-0000-0000000000b7', 'gb@x', '{"display_name":"GB"}'),
  ('00000000-0000-0000-0000-0000000000c7', 'gc@x', '{"display_name":"GC"}');
-- coins pinned to 100 so the arithmetic reads the same whatever new rooms start with
insert into rooms (id, name, invite_code, timezone, coins, created_by) values
  ('00000000-0000-0000-0000-0000000000e7', 'G', 'GGGGGG', 'UTC', 100, '00000000-0000-0000-0000-0000000000a7'),
  ('00000000-0000-0000-0000-0000000000e8', 'H', 'HHHHHH', 'UTC', 100, '00000000-0000-0000-0000-0000000000c7');
insert into room_members (room_id, user_id) values
  ('00000000-0000-0000-0000-0000000000e7', '00000000-0000-0000-0000-0000000000a7'),
  ('00000000-0000-0000-0000-0000000000e7', '00000000-0000-0000-0000-0000000000b7'),
  ('00000000-0000-0000-0000-0000000000e8', '00000000-0000-0000-0000-0000000000c7');
insert into games (key, name, kind, higher_is_better, enabled) values
  ('hi_game', 'High', 'score', true, true),
  ('lo_game', 'Low', 'score', false, true),
  ('turn_game', 'Turns', 'turn', true, true),
  ('off_game', 'Off', 'score', true, false);

create function pg_temp.as_u(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000' || u, false); end $$;
create function pg_temp.coins() returns int language sql as $$
  select coins from rooms where id = '00000000-0000-0000-0000-0000000000e7' $$;
create temp table ctx (k text primary key, v text);
grant all on ctx to authenticated;

set role authenticated;
select pg_temp.as_u('a7');

-- ---- starting a round
insert into ctx select 'r1', (public.start_game('00000000-0000-0000-0000-0000000000e7', 'hi_game')).id::text;
do $$ declare s public.game_sessions; begin
  select * into s from game_sessions where id = (select v::uuid from ctx where k = 'r1');
  assert s.status = 'active' and s.seed between 1 and 2147483646, 'new round should be active with a seed';
  assert s.started_by = '00000000-0000-0000-0000-0000000000a7' and s.turn_user is null, 'score rounds have no turn';
  assert (public.start_game('00000000-0000-0000-0000-0000000000e7', 'hi_game')).id = s.id, 'starting again must resume the same round';
  assert (select count(*) from game_sessions) = 1, 'one active round per game';
  begin perform public.start_game('00000000-0000-0000-0000-0000000000e7', 'off_game'); raise exception 'started a disabled game';
  exception when others then if sqlerrm <> 'unknown game' then raise; end if; end;
  begin perform public.start_game('00000000-0000-0000-0000-0000000000e7', 'nope'); raise exception 'started an unknown game';
  exception when others then if sqlerrm <> 'unknown game' then raise; end if; end;
end $$;

-- ---- the partner resumes the same round; outsiders can neither see nor use it
select pg_temp.as_u('b7');
do $$ begin
  assert (public.start_game('00000000-0000-0000-0000-0000000000e7', 'hi_game')).id = (select v::uuid from ctx where k = 'r1'),
    'the partner should join the same round';
end $$;
select pg_temp.as_u('c7');
do $$ begin
  assert (select count(*) from game_sessions) = 0, 'outsider sees a round';
  begin perform public.start_game('00000000-0000-0000-0000-0000000000e7', 'hi_game'); raise exception 'outsider started a round';
  exception when others then if sqlerrm <> 'not a member' then raise; end if; end;
  begin perform public.submit_score((select v::uuid from ctx where k = 'r1'), 5); raise exception 'outsider scored';
  exception when others then if sqlerrm <> 'not a member' then raise; end if; end;
end $$;

-- ---- scoring: coins, one score per person, finishing, winner
select pg_temp.as_u('a7');
do $$ declare r jsonb; begin
  r := public.submit_score((select v::uuid from ctx where k = 'r1'), 12, '{"moves":12}');
  assert (r->>'awarded')::int = 5 and (r->>'finished')::boolean = false and (r->>'earned_today')::int = 5, 'first score pays 5';
  assert pg_temp.coins() = 105, 'wallet should have 5 more';
  begin perform public.submit_score((select v::uuid from ctx where k = 'r1'), 99); raise exception 'scored twice';
  exception when others then if sqlerrm <> 'already played this round' then raise; end if; end;
  assert pg_temp.coins() = 105, 'a repeat must not pay';
  assert (select score from game_scores where user_id = auth.uid()) = 12, 'the first score stands';
end $$;
select pg_temp.as_u('b7');
do $$ declare r jsonb; begin
  r := public.submit_score((select v::uuid from ctx where k = 'r1'), 20);
  assert (r->>'finished')::boolean and (r->>'winner')::uuid = '00000000-0000-0000-0000-0000000000b7', 'higher score wins';
  assert pg_temp.coins() = 110, 'both players are paid the same flat amount, win or lose';
  assert (select status from game_sessions where id = (select v::uuid from ctx where k = 'r1')) = 'finished';
  assert (select count(*) from game_scores) = 2, 'both members can read both scores';
  begin perform public.submit_score((select v::uuid from ctx where k = 'r1'), 1); raise exception 'scored a finished round';
  exception when others then if sqlerrm <> 'this round is over' then raise; end if; end;
end $$;

-- ---- lower-is-better and ties
select pg_temp.as_u('a7');
insert into ctx select 'lo', (public.start_game('00000000-0000-0000-0000-0000000000e7', 'lo_game')).id::text;
select public.submit_score((select v::uuid from ctx where k = 'lo'), 30);
select pg_temp.as_u('b7');
do $$ declare r jsonb; begin
  r := public.submit_score((select v::uuid from ctx where k = 'lo'), 18);
  assert (r->>'winner')::uuid = '00000000-0000-0000-0000-0000000000b7', 'lower score wins when lower is better';
end $$;
select pg_temp.as_u('a7');
insert into ctx select 'tie', (public.start_game('00000000-0000-0000-0000-0000000000e7', 'hi_game')).id::text;
select public.submit_score((select v::uuid from ctx where k = 'tie'), 7);
select pg_temp.as_u('b7');
do $$ declare r jsonb; begin
  r := public.submit_score((select v::uuid from ctx where k = 'tie'), 7);
  assert (r->>'finished')::boolean and r->'winner' = 'null'::jsonb, 'equal scores are a tie';
end $$;

-- ---- the daily cap: 20 a person, 5 a round. Each of them has earned 15 so far (3 rounds), so one more
-- round pays them 5 each (20), and every round after that pays nothing.
select pg_temp.as_u('a7');
do $$ declare before int; r jsonb; begin
  before := pg_temp.coins();
  insert into ctx select 'c4', (public.start_game('00000000-0000-0000-0000-0000000000e7', 'hi_game')).id::text;
  r := public.submit_score((select v::uuid from ctx where k = 'c4'), 1);
  assert (r->>'awarded')::int = 5 and (r->>'earned_today')::int = 20, 'the fourth round reaches the cap';
  assert pg_temp.coins() = before + 5;
end $$;
select pg_temp.as_u('b7');
select public.submit_score((select v::uuid from ctx where k = 'c4'), 2);
select pg_temp.as_u('a7');
do $$ declare before int; r jsonb; begin
  before := pg_temp.coins();
  insert into ctx select 'c5', (public.start_game('00000000-0000-0000-0000-0000000000e7', 'hi_game')).id::text;
  r := public.submit_score((select v::uuid from ctx where k = 'c5'), 3);
  assert (r->>'awarded')::int = 0 and (r->>'earned_today')::int = 20, 'past the cap pays nothing';
  assert pg_temp.coins() = before, 'the wallet must not move past the cap';
end $$;
select pg_temp.as_u('b7');
select public.submit_score((select v::uuid from ctx where k = 'c5'), 4);
do $$ begin
  assert pg_temp.coins() = 100 + 40, 'exactly 20 coins each, however many rounds are played';
  assert (select coins from game_rewards where user_id = auth.uid()) = 20, 'earnings are tracked per person';
  assert (select count(*) from game_rewards) = 1, 'a member only sees their own earnings';
end $$;

-- ---- turn-based games are not scored through submit_score
select pg_temp.as_u('a7');
insert into ctx select 'turn', (public.start_game('00000000-0000-0000-0000-0000000000e7', 'turn_game')).id::text;
do $$ begin
  assert (select turn_user from game_sessions where id = (select v::uuid from ctx where k = 'turn')) = auth.uid(), 'the starter moves first';
  begin perform public.submit_score((select v::uuid from ctx where k = 'turn'), 3); raise exception 'scored a turn game';
  exception when others then if sqlerrm <> 'this game does not take scores' then raise; end if; end;
end $$;

-- ---- clients cannot write anything directly or call the internal reward function
do $$ begin
  begin insert into game_scores (session_id, room_id, user_id, score)
      values ((select v::uuid from ctx where k = 'turn'), '00000000-0000-0000-0000-0000000000e7', auth.uid(), 5);
    raise exception 'inserted a score';
  exception when insufficient_privilege then null; end;
  begin insert into game_sessions (room_id, game_key, started_by) values ('00000000-0000-0000-0000-0000000000e7', 'hi_game', auth.uid());
    raise exception 'inserted a round';
  exception when insufficient_privilege then null; end;
  begin update game_rewards set coins = 0; raise exception 'edited rewards';
  exception when insufficient_privilege then null; end;
  begin update game_sessions set status = 'finished'; raise exception 'edited a round';
  exception when insufficient_privilege then null; end;
  begin perform public.award_game_coins('00000000-0000-0000-0000-0000000000e7', auth.uid()); raise exception 'called the internal reward';
  exception when insufficient_privilege then null; end;
  begin update games set enabled = false; raise exception 'edited the game list';
  exception when insufficient_privilege then null; end;
end $$;

-- ---- expiry: a stale round cannot be scored, and starting the game replaces it
reset role;
update game_sessions set expires_at = now() - interval '1 minute' where id = (select v::uuid from ctx where k = 'turn');
update game_rewards set coins = 0; -- a fresh day for the next part
set role authenticated;
select pg_temp.as_u('a7');
insert into ctx select 'lo2', (public.start_game('00000000-0000-0000-0000-0000000000e7', 'lo_game')).id::text;
reset role;
update game_sessions set expires_at = now() - interval '1 minute' where id = (select v::uuid from ctx where k = 'lo2');
set role authenticated;
select pg_temp.as_u('a7');
do $$ begin
  begin perform public.submit_score((select v::uuid from ctx where k = 'lo2'), 3); raise exception 'scored an expired round';
  exception when others then if sqlerrm <> 'this round has expired' then raise; end if; end;
  assert (public.start_game('00000000-0000-0000-0000-0000000000e7', 'lo_game')).id <> (select v::uuid from ctx where k = 'lo2'),
    'a new round replaces the expired one';
  assert (select status from game_sessions where id = (select v::uuid from ctx where k = 'lo2')) = 'expired', 'the stale round is marked expired';
  assert (public.start_game('00000000-0000-0000-0000-0000000000e7', 'turn_game')).id <> (select v::uuid from ctx where k = 'turn'),
    'an expired turn game is replaced too';
end $$;
reset role;
\echo MINIGAME TESTS PASSED
