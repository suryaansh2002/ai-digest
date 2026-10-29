-- Phase 7: Web Push subscriptions + reminder bookkeeping.
-- The server (FastAPI, secret key) reads these to send; people only ever touch their own rows.

create table public.push_subscriptions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  endpoint text not null unique,
  p256dh text not null,
  auth text not null,
  user_agent text,
  created_at timestamptz not null default now()
);
create index push_subscriptions_user_idx on public.push_subscriptions(user_id);

alter table public.push_subscriptions enable row level security;
create policy "read own subscriptions" on public.push_subscriptions for select to authenticated
  using (user_id = auth.uid());
create policy "add own subscription" on public.push_subscriptions for insert to authenticated
  with check (user_id = auth.uid());
create policy "change own subscription" on public.push_subscriptions for update to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "remove own subscription" on public.push_subscriptions for delete to authenticated
  using (user_id = auth.uid());

-- Last local day a daily reminder went out for this room, so a repeated cron call can't double-send.
-- Members can't write it: rooms updates stay limited to the columns granted in 0001.
alter table public.rooms add column last_reminder_date date;
