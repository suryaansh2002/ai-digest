-- Renaming the house (issue #36). Members could already change rooms.name (column grant), but nothing
-- limited it: a blank, enormous or control-character name was accepted. Names are now trimmed and must be
-- 1 to 40 characters with no control characters, the same rule the room names inside a house follow.
create or replace function public.rooms_name_normalize() returns trigger
language plpgsql set search_path = pg_catalog as $$
begin
  new.name := btrim(new.name);
  return new;
end $$;

create trigger rooms_name_normalize before insert or update of name on public.rooms
  for each row execute function public.rooms_name_normalize();

alter table public.rooms add constraint rooms_name_valid
  check (char_length(name) between 1 and 40 and name !~ '[[:cntrl:]]') not valid;
-- Existing houses ("Our Nook" and friends) already satisfy it; this makes the database confirm that.
alter table public.rooms validate constraint rooms_name_valid;
