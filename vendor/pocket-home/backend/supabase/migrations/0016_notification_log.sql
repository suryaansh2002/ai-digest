-- Notification log (issue #39): what the server tried to send and what happened, so a missed push can be
-- diagnosed. Written only by the server (secret key); no policy lets a signed-in user read or write it.
create table public.notification_log (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  kind text not null,
  user_id uuid not null references auth.users(id) on delete cascade,
  status text not null check (status in ('sent', 'gone', 'failed', 'no_subscription')),
  attempts integer not null default 1,
  detail text
);
create index notification_log_recent_idx on public.notification_log(created_at desc);
alter table public.notification_log enable row level security;
revoke all on public.notification_log from anon, authenticated;
