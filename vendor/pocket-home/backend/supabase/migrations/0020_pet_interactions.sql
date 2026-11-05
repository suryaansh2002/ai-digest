-- Pet interactions (issue #11): petting and playing with a pet leaves a small, warm trace.
-- last_petted_at only ever moves forward and never affects hunger or coins: attention makes a pet look
-- loved for a while, and there is nothing to lose by not giving it. Clients cannot write the column
-- directly (the column grant on pets stays name-only); they go through pet_interact.
alter table public.pets add column if not exists last_petted_at timestamptz;

-- Records that a member petted or played with a pet. At most one write per pet every 10 seconds, so
-- tapping fast cannot flood the realtime feed. Either way the current row comes back.
create or replace function public.pet_interact(p_pet uuid)
returns public.pets language plpgsql security definer set search_path = public as $$
declare pt public.pets; updated public.pets;
begin
  select * into pt from pets where id = p_pet;
  if not found then raise exception 'pet not found'; end if;
  if not public.is_room_member(pt.room_id) then raise exception 'not a member'; end if;
  update pets set last_petted_at = now()
    where id = p_pet and (last_petted_at is null or last_petted_at < now() - interval '10 seconds')
    returning * into updated;
  if found then return updated; end if;
  return pt;
end $$;

revoke execute on function public.pet_interact(uuid) from public, anon;
grant execute on function public.pet_interact(uuid) to authenticated;
