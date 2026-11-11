-- Arrival notifications (issue #98): "Suryaansh is in the Living room" goes to your partner when you open the
-- app and they are not there, at most once per cooldown. This column is the cooldown: the time of the last
-- arrival notification sent for that person. Only the server (secret key) ever writes it; the existing
-- row-level security gives members read access to their house's memberships and no write access at all.
alter table public.room_members add column if not exists last_arrival_notified_at timestamptz;

notify pgrst, 'reload schema';
