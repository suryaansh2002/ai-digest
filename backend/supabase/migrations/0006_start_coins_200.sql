-- New rooms start with 200 coins (was 100). Existing rooms keep what they have.
alter table public.rooms alter column coins set default 200;
