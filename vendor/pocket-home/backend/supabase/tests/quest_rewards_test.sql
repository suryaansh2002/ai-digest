-- Simulates 8 days of both people posting (the date check trigger is switched off for the test)
-- and verifies coins and the streak, including the 7th-day bonus and a reset after a missed day.
\set ON_ERROR_STOP on
insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000000a1', 'qa@x'), ('00000000-0000-0000-0000-0000000000b1', 'qb@x');
-- coins pinned to 100 so the arithmetic below reads the same whatever new rooms start with
insert into rooms (id, name, invite_code, timezone, coins, created_by)
  values ('00000000-0000-0000-0000-0000000000f1', 'Q', 'QQQQQQ', 'UTC', 100, '00000000-0000-0000-0000-0000000000a1');
alter table quest_posts disable trigger quest_post_before_ins;

create function pg_temp.post(u text, d date) returns void language sql as $$
  insert into quest_posts(room_id, user_id, quest_date, prompt_key, photo_path)
  values ('00000000-0000-0000-0000-0000000000f1', ('00000000-0000-0000-0000-0000000000' || u)::uuid, d, 'q01', 'x');
$$;

-- Day 1: one post = +10, no streak yet
select pg_temp.post('a1', date '2026-01-01');
do $$ begin assert (select coins from rooms where id = '00000000-0000-0000-0000-0000000000f1') = 110, 'solo post should be +10'; assert (select streak_count from rooms where id = '00000000-0000-0000-0000-0000000000f1') = 0; end $$;
-- Day 1: second post = +10 + 20, streak 1
select pg_temp.post('b1', date '2026-01-01');
do $$ begin assert (select coins from rooms where id = '00000000-0000-0000-0000-0000000000f1') = 140, 'second post should be 10 + 20 bonus'; assert (select streak_count from rooms where id = '00000000-0000-0000-0000-0000000000f1') = 1; end $$;
-- Days 2-6: both post, streak climbs, +40 each day
select pg_temp.post('a1', d::date) from generate_series(date '2026-01-02', date '2026-01-06', interval '1 day') d;
select pg_temp.post('b1', d::date) from generate_series(date '2026-01-02', date '2026-01-06', interval '1 day') d;
do $$ begin assert (select streak_count from rooms where id = '00000000-0000-0000-0000-0000000000f1') = 6; assert (select coins from rooms where id = '00000000-0000-0000-0000-0000000000f1') = 140 + 5 * 40, 'days 2-6'; end $$;
-- Day 7: 10 + 20 + 50 weekly bonus on the second post
select pg_temp.post('a1', date '2026-01-07');
select pg_temp.post('b1', date '2026-01-07');
do $$ begin assert (select streak_count from rooms where id = '00000000-0000-0000-0000-0000000000f1') = 7; assert (select coins from rooms where id = '00000000-0000-0000-0000-0000000000f1') = 340 + 10 + 10 + 20 + 50, '7th day bonus'; end $$;
-- Skip Jan 8, post on Jan 9: streak resets to 1, best streak stays 7
select pg_temp.post('a1', date '2026-01-09');
select pg_temp.post('b1', date '2026-01-09');
do $$ begin assert (select streak_count from rooms where id = '00000000-0000-0000-0000-0000000000f1') = 1, 'streak should reset'; assert (select best_streak from rooms where id = '00000000-0000-0000-0000-0000000000f1') = 7; end $$;
-- Extra photos: up to 5 a day, only the first earns coins, the 6th is refused (cap trigger back on, real today)
alter table quest_posts enable trigger quest_post_before_ins;
do $$ declare rid uuid := '00000000-0000-0000-0000-0000000000f1'; c0 int; d date := (now() at time zone 'UTC')::date; begin
  c0 := (select coins from rooms where id = rid);
  insert into quest_posts(room_id,user_id,quest_date,prompt_key,photo_path) values (rid, '00000000-0000-0000-0000-0000000000a1', d, 'x', 'x');
  assert (select coins from rooms where id = rid) = c0 + 10, 'first photo of the day pays';
  for i in 2..5 loop
    insert into quest_posts(room_id,user_id,quest_date,prompt_key,photo_path) values (rid, '00000000-0000-0000-0000-0000000000a1', d, 'x', 'x');
  end loop;
  assert (select coins from rooms where id = rid) = c0 + 10, 'extra photos pay nothing';
  begin insert into quest_posts(room_id,user_id,quest_date,prompt_key,photo_path) values (rid, '00000000-0000-0000-0000-0000000000a1', d, 'x', 'x');
    raise exception 'sixth photo accepted';
  exception when others then if sqlerrm <> 'daily photo limit reached' then raise; end if; end;
  -- the partner's first photo still completes the day: +10 +20 and the streak moves
  insert into quest_posts(room_id,user_id,quest_date,prompt_key,photo_path) values (rid, '00000000-0000-0000-0000-0000000000b1', d, 'x', 'x');
  assert (select coins from rooms where id = rid) = c0 + 10 + 30, 'partner first photo pays the both-posted bonus';
end $$;
\echo QUEST REWARD CHECKS PASSED
