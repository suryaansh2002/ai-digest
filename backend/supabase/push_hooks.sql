-- Phase 7, run ONCE at deploy time (SQL Editor), after the FastAPI server has a public URL.
-- Replace the two placeholders first. Needs the pg_net and pg_cron extensions
-- (Supabase dashboard: Database, Extensions: turn both on).
--
--   <SERVER_URL>      the server's public address INCLUDING the /pocket mount, e.g. https://ai-digest.suryaanshrathinam.com/pocket   (no trailing slash)
--   <WEBHOOK_SECRET>  the same value as POCKET_WEBHOOK_SECRET in the server's env vars
--
-- Do NOT commit this file with real values filled in.

create extension if not exists pg_net;
create extension if not exists pg_cron;

-- 1) Partner notification: after a quest post is inserted, tell the server (fire-and-forget).
--    pg_net queues the call and returns at once, and the trigger swallows any error, so a
--    down or sleeping server can never make posting fail.
create or replace function public.notify_quest_posted() returns trigger
language plpgsql security definer set search_path = public, extensions as $$
begin
  begin
    perform net.http_post(
      url := '<SERVER_URL>/v1/hooks/quest-posted',
      headers := jsonb_build_object('Content-Type', 'application/json', 'x-webhook-secret', '<WEBHOOK_SECRET>'),
      body := jsonb_build_object('type', 'INSERT', 'table', 'quest_posts', 'record', to_jsonb(new)),
      timeout_milliseconds := 8000
    );
  exception when others then
    null;
  end;
  return new;
end $$;
revoke all on function public.notify_quest_posted() from public, anon, authenticated;

drop trigger if exists quest_posted_push on public.quest_posts;
create trigger quest_posted_push after insert on public.quest_posts
  for each row execute function public.notify_quest_posted();

-- 2) Daily reminder (#65): the job runs every 15 minutes, but the server only acts on a house during its own
--    reminder hour (POCKET_REMINDER_HOUR, default 23 = 11pm in the house's time zone, so it follows daylight
--    saving too). The four runs inside that hour are retries: the server still reminds a house at most once
--    per local day, and only people who haven't posted yet.
select cron.unschedule('pocket-daily-reminder') where exists (select 1 from cron.job where jobname = 'pocket-daily-reminder');
select cron.schedule('pocket-daily-reminder', '*/15 * * * *', $job$
  select net.http_post(
    url := '<SERVER_URL>/v1/jobs/daily-reminder',
    headers := jsonb_build_object('Content-Type', 'application/json', 'x-webhook-secret', '<WEBHOOK_SECRET>'),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000
  );
$job$);

-- 3) Random fun messages (#12): hourly. Each run gives every room a ~25% chance of one message to one
--    person, so they arrive at no fixed time. The server never repeats a message back to back.
select cron.unschedule('pocket-fun-nudge') where exists (select 1 from cron.job where jobname = 'pocket-fun-nudge');
select cron.schedule('pocket-fun-nudge', '0 * * * *', $job$
  select net.http_post(
    url := '<SERVER_URL>/v1/jobs/fun-nudge',
    headers := jsonb_build_object('Content-Type', 'application/json', 'x-webhook-secret', '<WEBHOOK_SECRET>'),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000
  );
$job$);

-- 4) Hungry pets (#12): every 30 minutes. A pet that drops below 30 fullness notifies both players once;
--    it is announced again only after it has been fed and gets hungry again.
select cron.unschedule('pocket-hungry-pets') where exists (select 1 from cron.job where jobname = 'pocket-hungry-pets');
select cron.schedule('pocket-hungry-pets', '*/30 * * * *', $job$
  select net.http_post(
    url := '<SERVER_URL>/v1/jobs/hungry-pets',
    headers := jsonb_build_object('Content-Type', 'application/json', 'x-webhook-secret', '<WEBHOOK_SECRET>'),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000
  );
$job$);

-- 5) Mini-games (#8): tell the partner when a score arrives (their turn to beat it, or the round is
--    finished) and when a turn-based game passes the turn. Same fire-and-forget pattern as quest posts.
create or replace function public.notify_game_event() returns trigger
language plpgsql security definer set search_path = public, extensions as $$
begin
  begin
    perform net.http_post(
      url := '<SERVER_URL>/v1/hooks/game-turn',
      headers := jsonb_build_object('Content-Type', 'application/json', 'x-webhook-secret', '<WEBHOOK_SECRET>'),
      body := jsonb_build_object('type', tg_op, 'table', tg_table_name, 'record', to_jsonb(new),
                                 'old_record', case when tg_op = 'UPDATE' then to_jsonb(old) end),
      timeout_milliseconds := 5000
    );
  exception when others then
    null;
  end;
  return new;
end $$;
revoke all on function public.notify_game_event() from public, anon, authenticated;

drop trigger if exists game_score_push on public.game_scores;
create trigger game_score_push after insert on public.game_scores
  for each row execute function public.notify_game_event();
drop trigger if exists game_turn_push on public.game_sessions;
create trigger game_turn_push after update of turn_user on public.game_sessions
  for each row when (new.turn_user is distinct from old.turn_user) execute function public.notify_game_event();
