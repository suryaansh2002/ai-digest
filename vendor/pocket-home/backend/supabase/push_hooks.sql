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
      timeout_milliseconds := 5000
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

-- 2) Daily reminder: once a day. pg_cron uses UTC: 11:00 UTC = 19:00 in Singapore. Change to taste.
--    The server only reminds people who haven't posted yet, and at most once per room-local day.
select cron.unschedule('pocket-daily-reminder') where exists (select 1 from cron.job where jobname = 'pocket-daily-reminder');
select cron.schedule('pocket-daily-reminder', '0 11 * * *', $job$
  select net.http_post(
    url := '<SERVER_URL>/v1/jobs/daily-reminder',
    headers := jsonb_build_object('Content-Type', 'application/json', 'x-webhook-secret', '<WEBHOOK_SECRET>'),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000
  );
$job$);
