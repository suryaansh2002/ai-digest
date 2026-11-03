-- Server-side notification bookkeeping (issue #12). Both columns are written only by the server
-- (secret key); authenticated users already have column-level update grants that exclude them.

-- One hungry-pet push per hunger episode: set when we notify, cleared once the pet is fed.
alter table public.pets add column hungry_notified_at timestamptz;

-- The last random fun message sent to this person, so it never repeats back to back.
alter table public.room_members add column last_fun_message text;
