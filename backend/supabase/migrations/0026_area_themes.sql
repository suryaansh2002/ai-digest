-- Canonical per-area appearance. Old clients retain the starter living-room
-- rooms.wall_key/floor_key projection; all application writers lock house first.
-- Apply the whole file in one transaction (CLI / scratch runner own it).

do $$ declare style_columns integer; had_contract boolean; begin
  select count(*) into style_columns from pg_attribute where attrelid='public.areas'::regclass
    and attname in ('wall_key','floor_key','theme_revision') and not attisdropped;
  select exists(select 1 from pg_attribute where attrelid='public.rooms'::regclass
    and attname='area_theme_contract_version' and not attisdropped) into had_contract;
  if not ((style_columns=0 and not had_contract) or (style_columns=3 and had_contract)) then
    raise exception 'partial_area_theme_schema';
  end if;
  alter table public.rooms add column if not exists area_theme_contract_version smallint not null default 1;
  alter table public.areas add column if not exists wall_key text not null default 'wall_default';
  alter table public.areas add column if not exists floor_key text not null default 'floor_default';
  alter table public.areas add column if not exists theme_revision integer not null default 0;
  -- Backfill once, before guards exist. Replays never overwrite canonical area
  -- values using the compatibility projection, nor reset paid-room styles.
  if not had_contract then
    update public.areas a set wall_key=h.wall_key,floor_key=h.floor_key
    from public.rooms h where a.room_id=h.id and a.template_key='living_room' and a.starter_slot=1;
  end if;
end $$;

-- Backfill queues the existing deferred area-integrity trigger on populated
-- houses. Run those checks before later DDL; PostgreSQL forbids ALTER TABLE
-- with pending events. This changes timing only inside the migration transaction.
set constraints all immediate;

do $$ begin
  if not exists(select 1 from pg_constraint where conrelid='public.rooms'::regclass and conname='rooms_area_theme_contract_check') then
    alter table public.rooms add constraint rooms_area_theme_contract_check check (area_theme_contract_version=1);
  end if;
  if not exists(select 1 from pg_constraint where conrelid='public.areas'::regclass and conname='areas_theme_revision_check') then
    alter table public.areas add constraint areas_theme_revision_check check (theme_revision>=0);
  end if;
end $$;

create or replace function public.validate_area_theme(p_wall text,p_floor text) returns void
language plpgsql security definer set search_path=pg_catalog as $$
begin
  -- Lock in a fixed kind order. Catalogue edits cannot race an accepted choice.
  -- Defaults may be non-purchasable; paid themes have no entitlement in v1.
  perform 1 from public.catalog where key=p_wall and kind='wall' and price=0 for share;
  if not found then raise exception 'invalid_area_wall'; end if;
  perform 1 from public.catalog where key=p_floor and kind='floor' and price=0 for share;
  if not found then raise exception 'invalid_area_floor'; end if;
end $$;

create or replace function public.area_theme_guard() returns trigger
language plpgsql security invoker set search_path=pg_catalog as $$
declare h public.rooms;
begin
  if current_user in ('authenticated','anon') then
    raise exception 'area_theme_rpc_required' using errcode='42501';
  end if;
  if tg_op='INSERT' then
    if new.theme_revision is distinct from 0 then raise exception 'invalid_initial_theme_revision'; end if;
    if new.template_key='living_room' and new.starter_slot=1 then
      select * into h from public.rooms where id=new.room_id;
      new.wall_key:=h.wall_key; new.floor_key:=h.floor_key;
    end if;
  else
    if new.theme_revision is distinct from old.theme_revision then
      raise exception 'area_theme_revision_is_managed';
    end if;
    if (new.wall_key,new.floor_key) is not distinct from (old.wall_key,old.floor_key) then return new; end if;
    if old.theme_revision=2147483647 then raise exception 'area_theme_revision_exhausted'; end if;
    new.theme_revision:=old.theme_revision+1;
  end if;
  perform public.validate_area_theme(new.wall_key,new.floor_key);
  return new;
end $$;
create or replace trigger areas_20_theme_guard before insert or update of wall_key,floor_key,theme_revision on public.areas
for each row execute function public.area_theme_guard();

create or replace function public.living_theme_to_house() returns trigger
language plpgsql security definer set search_path=pg_catalog as $$
begin
  -- RPCs already own the house lock before touching this area. Trusted
  -- maintenance must use that same house -> area ordering (see release notes).
  if new.template_key='living_room' and new.starter_slot=1 then
    update public.rooms set wall_key=new.wall_key,floor_key=new.floor_key where id=new.room_id
      and (wall_key,floor_key) is distinct from (new.wall_key,new.floor_key);
  end if;
  return new;
end $$;
create or replace trigger areas_30_living_theme after update of wall_key,floor_key on public.areas
for each row when (old.wall_key is distinct from new.wall_key or old.floor_key is distinct from new.floor_key)
execute function public.living_theme_to_house();

create or replace function public.house_theme_guard() returns trigger
language plpgsql security definer set search_path=pg_catalog as $$
begin
  if tg_op='INSERT' or (new.wall_key,new.floor_key) is distinct from (old.wall_key,old.floor_key) then
    perform public.validate_area_theme(new.wall_key,new.floor_key);
  end if;
  return new;
end $$;
create or replace trigger rooms_30_theme_guard before insert or update of wall_key,floor_key on public.rooms
for each row execute function public.house_theme_guard();

create or replace function public.house_theme_to_living() returns trigger
language plpgsql security definer set search_path=pg_catalog as $$
begin
  -- Legacy PATCH already locks the house row. The distinct predicate stops
  -- reciprocal triggers without trigger-depth flags or client-settable bypasses.
  update public.areas set wall_key=new.wall_key,floor_key=new.floor_key
    where room_id=new.id and template_key='living_room' and starter_slot=1
    and (wall_key,floor_key) is distinct from (new.wall_key,new.floor_key);
  return new;
end $$;
create or replace trigger rooms_40_theme_to_living after update of wall_key,floor_key on public.rooms
for each row when (old.wall_key is distinct from new.wall_key or old.floor_key is distinct from new.floor_key)
execute function public.house_theme_to_living();

create or replace function public.set_area_theme(
  p_room uuid,p_area uuid,p_wall_key text,p_floor_key text,p_expected_revision integer
) returns public.areas
language plpgsql security definer set search_path=pg_catalog as $$
declare h public.rooms; a public.areas;
begin
  if auth.uid() is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  if p_expected_revision is null or p_expected_revision<0 then raise exception 'invalid_theme_revision'; end if;
  select * into h from public.rooms where id=p_room for update;
  select * into a from public.areas where id=p_area and room_id=p_room for update;
  if not found then raise exception 'area_not_found'; end if;
  if not h.area_expansion_enabled and not (a.template_key='living_room' and a.starter_slot=1) then
    raise exception 'area_expansion_not_enabled';
  end if;
  if a.theme_revision<>p_expected_revision then raise exception 'area_theme_conflict'; end if;
  perform public.validate_area_theme(p_wall_key,p_floor_key);
  if (a.wall_key,a.floor_key) is distinct from (p_wall_key,p_floor_key) then
    update public.areas set wall_key=p_wall_key,floor_key=p_floor_key where id=a.id returning * into a;
  end if;
  return a;
end $$;

revoke update (area_theme_contract_version) on public.rooms from public,anon,authenticated;
revoke update (wall_key,floor_key,theme_revision) on public.areas from public,anon,authenticated;
revoke all on function public.validate_area_theme(text,text),public.area_theme_guard(),
  public.living_theme_to_house(),public.house_theme_guard(),public.house_theme_to_living(),
  public.set_area_theme(uuid,uuid,text,text,integer) from public,anon,authenticated;
grant execute on function public.set_area_theme(uuid,uuid,text,text,integer) to authenticated;

notify pgrst,'reload schema';
