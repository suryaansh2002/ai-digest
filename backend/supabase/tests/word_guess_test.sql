-- Word guess (issue #19, migration 0019): scoring, secrecy, finishing and rewards.
\set ON_ERROR_STOP on
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-0000000000a4', 'w1@x', '{"display_name":"W1"}'),
  ('00000000-0000-0000-0000-0000000000b4', 'w2@x', '{"display_name":"W2"}'),
  ('00000000-0000-0000-0000-0000000000c4', 'w3@x', '{"display_name":"W3"}');
insert into rooms (id, name, invite_code, timezone, coins, created_by)
  values ('00000000-0000-0000-0000-0000000000e4', 'W', 'WWWWWW', 'UTC', 100, '00000000-0000-0000-0000-0000000000a4');
insert into room_members (room_id, user_id) values
  ('00000000-0000-0000-0000-0000000000e4', '00000000-0000-0000-0000-0000000000a4'),
  ('00000000-0000-0000-0000-0000000000e4', '00000000-0000-0000-0000-0000000000b4');

-- ---- the answers table
do $$ begin
  assert (select count(*) from word_answers) >= 500, 'there should be a few hundred answers';
  assert (select count(distinct word) from word_answers) = (select count(*) from word_answers), 'answers are unique';
end $$;

-- ---- how a guess is scored (the usual rule for repeated letters)
do $$ begin
  assert public.word_pattern('crane', 'crane') = 'ggggg';
  assert public.word_pattern('crane', 'slate') = 'xxgxg', 'a and e are right, the rest absent';
  assert public.word_pattern('apple', 'paper') = 'yygyx', 'p twice in the guess: one green, one yellow';
  assert public.word_pattern('robot', 'floor') = 'xxygy', 'o twice in the guess but also twice in the word';
  assert public.word_pattern('speed', 'abide') = 'xxxyy', 'd and e are in the word elsewhere';
  assert public.word_pattern('hello', 'llama') = 'yyxxx', 'both l in the guess find a copy of l in the word';
  assert public.word_pattern('hello', 'lllll') = 'xxggx', 'greens use up the copies: no yellow is left for the other l';
  assert public.word_pattern('crane', 'rrrrr') = 'xgxxx', 'one r in the word: one green, no yellows';
  assert public.word_pattern('abbey', 'babes') = 'yyggx' , 'b b e: two greens, an a and a b show yellow';
  assert public.word_pattern('shade', 'zzzzz') = 'xxxxx';
end $$;

create function pg_temp.as_u(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000' || u, false); end $$;
create function pg_temp.coins() returns int language sql as $$ select coins from rooms where id = '00000000-0000-0000-0000-0000000000e4' $$;
create temp table ctx (k text primary key, v text);
grant all on ctx to authenticated;

-- A round with a known answer.
set role authenticated;
select pg_temp.as_u('a4');
insert into ctx select 'r1', (public.start_game('00000000-0000-0000-0000-0000000000e4', 'word_guess')).id::text;
reset role;
update game_sessions set seed = 12345 where id = (select v::uuid from ctx where k = 'r1');
insert into ctx select 'ans1', public.word_answer_for(12345);
-- Seven words that are not the answer, chosen here as the server (a player cannot read the table).
insert into ctx select 'w' || i, word from (select word, row_number() over (order by id) i from word_answers where word <> (select v from ctx where k = 'ans1') limit 7) x;
do $$ begin
  assert (select state::text not like '%' || (select v from ctx where k = 'ans1') || '%' from game_sessions where id = (select v::uuid from ctx where k = 'r1')),
    'the answer must not be stored anywhere a client can read it';
end $$;

set role authenticated;
-- ---- closed tables and functions
do $$ begin
  begin perform count(*) from word_answers; raise exception 'read the answers';
  exception when insufficient_privilege then null; end;
  begin perform count(*) from word_guesses; raise exception 'read the guesses';
  exception when insufficient_privilege then null; end;
  begin perform public.word_answer_for(12345); raise exception 'called the answer lookup';
  exception when insufficient_privilege then null; end;
  begin perform public.word_pattern('crane', 'slate'); raise exception 'called the scorer';
  exception when insufficient_privilege then null; end;
end $$;

-- ---- an outsider can do nothing
select pg_temp.as_u('c4');
do $$ begin
  begin perform public.word_guess((select v::uuid from ctx where k = 'r1'), 'about'); raise exception 'an outsider guessed';
  exception when others then if sqlerrm <> 'not a member' then raise; end if; end;
  begin perform public.word_state((select v::uuid from ctx where k = 'r1')); raise exception 'an outsider read the state';
  exception when others then if sqlerrm <> 'not a member' then raise; end if; end;
end $$;

-- ---- guesses must be five letters
select pg_temp.as_u('b4');
do $$ declare bad text; begin
  foreach bad in array array['abc', 'abcdef', 'ab1de', 'ab de', '']::text[] loop
    begin perform public.word_guess((select v::uuid from ctx where k = 'r1'), bad); raise exception 'accepted %', bad;
    exception when others then if sqlerrm <> 'invalid guess' then raise; end if; end;
  end loop;
  begin perform public.word_guess((select v::uuid from ctx where k = 'r1'), null); raise exception 'accepted null';
  exception when others then if sqlerrm <> 'invalid guess' then raise; end if; end;
end $$;

-- ---- a wrong guess shows a pattern but no answer, and the partner cannot see it
do $$ declare r jsonb; st jsonb; begin
  r := public.word_guess((select v::uuid from ctx where k = 'r1'), upper('  ' || (select v from ctx where k = 'w1') || ' '));
  assert (r ->> 'n')::int = 1 and r ->> 'pattern' ~ '^[gyx]{5}$' and not (r ->> 'solved')::boolean and not (r ->> 'over')::boolean;
  assert r -> 'answer' = 'null'::jsonb, 'the answer stays hidden while you are still playing';
  st := public.word_state((select v::uuid from ctx where k = 'r1'));
  assert jsonb_array_length(st -> 'guesses') = 1 and st -> 'answer' = 'null'::jsonb;
end $$;
select pg_temp.as_u('a4');
do $$ declare st jsonb; begin
  st := public.word_state((select v::uuid from ctx where k = 'r1'));
  assert jsonb_array_length(st -> 'guesses') = 0, 'a partner sees none of your guesses';
end $$;

-- ---- solving: score is the number of guesses, the answer is shown, coins are paid, the round waits
do $$ declare before int := pg_temp.coins(); r jsonb; begin
  perform public.word_guess((select v::uuid from ctx where k = 'r1'), (select v from ctx where k = 'w1'));
  perform public.word_guess((select v::uuid from ctx where k = 'r1'), (select v from ctx where k = 'w2'));
  r := public.word_guess((select v::uuid from ctx where k = 'r1'), (select v from ctx where k = 'ans1'));
  assert (r ->> 'solved')::boolean and (r ->> 'over')::boolean and (r ->> 'n')::int = 3 and (r ->> 'score')::int = 3;
  assert r ->> 'pattern' = 'ggggg' and r ->> 'answer' = (select v from ctx where k = 'ans1');
  assert (r ->> 'awarded')::int = 5 and not (r ->> 'round_finished')::boolean, 'paid, but the round waits for the partner';
  assert pg_temp.coins() = before + 5;
  assert (select score from game_scores where user_id = auth.uid()) = 3;
  assert (select details::text not like '%' || (select v from ctx where k = 'ans1') || '%' from game_scores where user_id = auth.uid()), 'the score row does not give the answer away';
  begin perform public.word_guess((select v::uuid from ctx where k = 'r1'), 'about'); raise exception 'guessed after finishing';
  exception when others then if sqlerrm <> 'already finished' then raise; end if; end;
  assert (public.word_state((select v::uuid from ctx where k = 'r1')) ->> 'answer') = (select v from ctx where k = 'ans1'), 'you can see the answer once you are done';
end $$;

-- ---- the partner still cannot see it, then fails six times: score 7, the round finishes, a4 wins
select pg_temp.as_u('b4');
do $$ declare before int := pg_temp.coins(); r jsonb; w text; i int := 1; begin
  assert public.word_state((select v::uuid from ctx where k = 'r1')) -> 'answer' = 'null'::jsonb, 'still playing: no answer yet';
  for w in select v from ctx where k in ('w3', 'w4', 'w5', 'w6', 'w7') order by k loop
    r := public.word_guess((select v::uuid from ctx where k = 'r1'), w); i := i + 1;
  end loop;
  assert (r ->> 'n')::int = 6 and (r ->> 'over')::boolean and not (r ->> 'solved')::boolean and (r ->> 'score')::int = 7, 'six misses score 7';
  assert r ->> 'answer' = (select v from ctx where k = 'ans1'), 'a failed game still shows the answer';
  assert (r ->> 'round_finished')::boolean and (r -> 'winner')::text = '"00000000-0000-0000-0000-0000000000a4"', 'fewer guesses wins';
  assert pg_temp.coins() = before + 5, 'a miss is paid the same flat amount';
  assert (select status from game_sessions where id = (select v::uuid from ctx where k = 'r1')) = 'finished';
  begin perform public.word_guess((select v::uuid from ctx where k = 'r1'), 'about'); raise exception 'guessed in a finished round';
  exception when others then if sqlerrm <> 'this round is over' then raise; end if; end;
end $$;

-- ---- once the round is over both can see how each did, but not through a table
do $$ begin
  assert (select count(*) from game_scores where session_id = (select v::uuid from ctx where k = 'r1')) = 2;
  assert (select winner from game_sessions where id = (select v::uuid from ctx where k = 'r1')) = '00000000-0000-0000-0000-0000000000a4';
end $$;

-- ---- a tie: both solve in the same number of guesses
reset role;
update game_rewards set coins = 0;
set role authenticated;
select pg_temp.as_u('a4');
insert into ctx select 'r2', (public.start_game('00000000-0000-0000-0000-0000000000e4', 'word_guess')).id::text;
reset role;
update game_sessions set seed = 777 where id = (select v::uuid from ctx where k = 'r2');
insert into ctx select 'ans2', public.word_answer_for(777);
set role authenticated;
do $$ declare r jsonb; begin
  perform pg_temp.as_u('a4');
  perform public.word_guess((select v::uuid from ctx where k = 'r2'), (select v from ctx where k = 'ans2'));
  perform pg_temp.as_u('b4');
  r := public.word_guess((select v::uuid from ctx where k = 'r2'), (select v from ctx where k = 'ans2'));
  assert (r ->> 'round_finished')::boolean and r -> 'winner' = 'null'::jsonb, 'equal scores are a tie';
end $$;

-- ---- different seeds give different words, the same seed the same word
reset role;
do $$ begin
  assert public.word_answer_for(1) = public.word_answer_for(1);
  assert (select count(distinct public.word_answer_for(i)) from generate_series(1, 200) i) > 100, 'seeds spread across the list';
end $$;

-- ---- an expired round cannot be played
set role authenticated;
select pg_temp.as_u('a4');
insert into ctx select 'r3', (public.start_game('00000000-0000-0000-0000-0000000000e4', 'word_guess')).id::text;
reset role;
update game_sessions set expires_at = now() - interval '1 minute' where id = (select v::uuid from ctx where k = 'r3');
set role authenticated;
select pg_temp.as_u('a4');
do $$ begin
  begin perform public.word_guess((select v::uuid from ctx where k = 'r3'), 'about'); raise exception 'guessed in an expired round';
  exception when others then if sqlerrm <> 'this round has expired' then raise; end if; end;
  -- and the score-game function refuses this kind of round
  begin perform public.submit_score((select v::uuid from ctx where k = 'r3'), 1); raise exception 'scored a server-scored game';
  exception when others then if sqlerrm not in ('this game does not take scores') then raise; end if; end;
end $$;
reset role;
\echo WORD GUESS TESTS PASSED
