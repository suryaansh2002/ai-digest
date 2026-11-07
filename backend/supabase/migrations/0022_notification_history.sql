-- Notification history (issue #85): what was sent to whom, in words, so both people can look back at their
-- nudges and notifications. Written only by the server (secret key). A signed-in user can read a row only if
-- they received it or sent it; nobody can write, change or delete a row from the app.
create table public.notification_history (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  recipient_id uuid not null references auth.users(id) on delete cascade,
  -- The person who caused it (a nudge, a posted photo); null for messages from the app itself.
  sender_id uuid references auth.users(id) on delete set null,
  -- Kind of message, matching the push tag: nudge, quest-posted, daily-reminder, pet-hungry...
  kind text not null,
  -- For a nudge, the preset the sender picked (miss, hug, ...), so the sender's view can name it.
  key text,
  title text not null,
  body text not null,
  status text not null check (status in ('sent', 'failed', 'no_subscription'))
);
create index notification_history_recipient_idx on public.notification_history(recipient_id, created_at desc);
create index notification_history_sender_idx on public.notification_history(sender_id, created_at desc);

alter table public.notification_history enable row level security;
revoke all on public.notification_history from anon, authenticated;
grant select on public.notification_history to authenticated;
create policy notification_history_read on public.notification_history for select to authenticated
  using (recipient_id = auth.uid() or sender_id = auth.uid());
