-- Simulates 8 days of both people posting (the date check trigger is switched off for the test)
-- and verifies coins and the streak, including the 7th-day bonus and a reset after a missed day.
\set ON_ERROR_STOP on
insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000000a1', 'qa@x'), ('00000000-0000-0000-0000-0000000000b1', 'qb@x');
insert into rooms (id, name, invite_code, timezone, created_by)
  values ('00000000-0000-0000-0000-0000000000f1', 'Q', 'QQQQQQ', 'UTC', '00000000-0000-0000-0000-0000000000a1');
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
\echo QUEST REWARD CHECKS PASSED
