-- Additive furniture placement contract. Apply atomically; rotation remains off.
-- Current clients keep the seven-argument RPC while the house requires contract 1.

alter table public.catalog add column if not exists allowed_rotations smallint[] not null default array[0]::smallint[];
alter table public.items add column if not exists rotation smallint not null default 0;
alter table public.items add column if not exists placement_version integer not null default 0;
alter table public.rooms add column if not exists furniture_rotation_enabled boolean not null default false;
alter table public.rooms add column if not exists furniture_contract_version smallint not null default 1;

do $$ begin
  if not exists (select 1 from pg_constraint where conrelid='public.catalog'::regclass and conname='catalog_allowed_rotations_check') then
    alter table public.catalog add constraint catalog_allowed_rotations_check check (
      allowed_rotations in (
        array[0]::smallint[], array[0,90]::smallint[], array[0,180]::smallint[], array[0,270]::smallint[],
        array[0,90,180]::smallint[], array[0,90,270]::smallint[], array[0,180,270]::smallint[], array[0,90,180,270]::smallint[]
      )
    );
  end if;
  if not exists (select 1 from pg_constraint where conrelid='public.items'::regclass and conname='items_rotation_check') then
    alter table public.items add constraint items_rotation_check check (rotation in (0,90,180,270));
  end if;
  if not exists (select 1 from pg_constraint where conrelid='public.items'::regclass and conname='items_placement_version_check') then
    alter table public.items add constraint items_placement_version_check check (placement_version >= 0);
  end if;
  if not exists (select 1 from pg_constraint where conrelid='public.rooms'::regclass and conname='rooms_furniture_contract_check') then
    alter table public.rooms add constraint rooms_furniture_contract_check check (
      furniture_contract_version in (1,2) and (not furniture_rotation_enabled or furniture_contract_version=2)
    );
  end if;
end $$;

create or replace function public.furniture_house_policy_guard() returns trigger
language plpgsql security invoker set search_path=pg_catalog as $$
begin
  if tg_op='UPDATE' and new.furniture_contract_version < old.furniture_contract_version then
    raise exception 'furniture_contract_downgrade';
  end if;
  return new;
end $$;
create or replace trigger rooms_20_furniture_policy before insert or update on public.rooms
for each row execute function public.furniture_house_policy_guard();

-- A catalogue update holds its row lock. Pose writers take FOR SHARE on that
-- same row before validation, so removal cannot race a newly committed facing.
create or replace function public.furniture_catalog_policy_guard() returns trigger
language plpgsql security invoker set search_path=pg_catalog as $$
begin
  if new.allowed_rotations is distinct from old.allowed_rotations and exists (
    select 1 from public.items i where i.item_key=old.key and not (i.rotation=any(new.allowed_rotations))
  ) then raise exception 'furniture_rotation_in_use'; end if;
  return new;
end $$;
create or replace trigger catalog_20_rotation_policy before update of allowed_rotations on public.catalog
for each row execute function public.furniture_catalog_policy_guard();

-- Invoker identity (not a client-settable flag/header) protects against direct
-- authenticated writes even if a later grant accidentally reopens a column.
-- Runs after area normalization, and increments versions for every actual pose
-- change, including trusted maintenance writes. Callers cannot assign versions.
create or replace function public.furniture_item_pose_guard() returns trigger
language plpgsql security invoker set search_path=pg_catalog as $$
declare h public.rooms;
begin
  if current_user in ('authenticated','anon') then
    raise exception 'furniture_placement_rpc_required' using errcode='42501';
  end if;
  if tg_op='INSERT' then
    if new.rotation is distinct from 0 or new.placement_version is distinct from 0 then
      raise exception 'invalid_initial_furniture_pose';
    end if;
  else
    if new.placement_version is distinct from old.placement_version then
      raise exception 'furniture_version_is_managed';
    end if;
    if new.rotation is distinct from old.rotation then
      select * into h from public.rooms where id=new.room_id;
      if not h.furniture_rotation_enabled or h.furniture_contract_version<>2 then
        raise exception 'furniture_rotation_not_enabled';
      end if;
    end if;
    if (new.room_id,new.item_key,new.area_id,new.is_placed,new.tile_x,new.tile_y,new.flipped,new.rotation)
       is distinct from (old.room_id,old.item_key,old.area_id,old.is_placed,old.tile_x,old.tile_y,old.flipped,old.rotation) then
      if old.placement_version=2147483647 then raise exception 'furniture_version_exhausted'; end if;
      new.placement_version:=old.placement_version+1;
    end if;
  end if;
  perform 1 from public.catalog c where c.key=new.item_key and new.rotation=any(c.allowed_rotations) for share;
  if not found then raise exception 'unsupported_item_rotation'; end if;
  return new;
end $$;
create or replace trigger items_20_furniture_pose before insert or update on public.items
for each row execute function public.furniture_item_pose_guard();

create or replace function public.set_item_placement_v2(
  p_room uuid,p_item uuid,p_area uuid,p_is_placed boolean,p_tile_x smallint,p_tile_y smallint,p_flipped boolean,
  p_rotation smallint,p_expected_version integer
) returns public.items
language plpgsql security definer set search_path=pg_catalog as $$
declare result public.items;
begin
  if auth.uid() is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  if p_expected_version is null or p_expected_version<0 then raise exception 'invalid_placement_version'; end if;
  if p_rotation is null or p_rotation not in (0,90,180,270) then raise exception 'unsupported_item_rotation'; end if;
  if p_is_placed is null or p_flipped is null or
     (p_is_placed and (p_area is null or p_tile_x is null or p_tile_y is null)) or
     (not p_is_placed and (p_area is not null or p_tile_x is not null or p_tile_y is not null)) then
    raise exception 'invalid_item_placement';
  end if;
  -- Existing app-wide order: house, then item. PostgreSQL rechecks the locked
  -- item after a competing transaction commits; the expected version stays old.
  perform 1 from public.rooms where id=p_room for update;
  select * into result from public.items where id=p_item and room_id=p_room for update;
  if not found then raise exception 'item_not_found'; end if;
  if result.placement_version<>p_expected_version then raise exception 'item_placement_conflict'; end if;
  if p_is_placed and not exists (select 1 from public.areas where id=p_area and room_id=p_room) then
    raise exception 'invalid_item_area';
  end if;
  -- No-op retries with the CURRENT version do not publish another write/event.
  -- Stale versions were rejected above, even if the target happens to match.
  if (result.area_id,result.is_placed,result.tile_x,result.tile_y,result.flipped,result.rotation)
     is not distinct from (p_area,p_is_placed,p_tile_x,p_tile_y,p_flipped,p_rotation) then return result; end if;
  update public.items set area_id=p_area,is_placed=p_is_placed,tile_x=p_tile_x,tile_y=p_tile_y,
    flipped=p_flipped,rotation=p_rotation where id=p_item and room_id=p_room returning * into result;
  return result;
end $$;

create or replace function public.set_item_placement(
  p_room uuid,p_item uuid,p_area uuid,p_is_placed boolean,p_tile_x smallint,p_tile_y smallint,p_flipped boolean
) returns public.items
language plpgsql security definer set search_path=pg_catalog as $$
declare h public.rooms; item public.items;
begin
  if auth.uid() is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  select * into h from public.rooms where id=p_room for update;
  if h.furniture_contract_version<>1 then raise exception 'furniture_client_update_required'; end if;
  select * into item from public.items where id=p_item and room_id=p_room for update;
  if not found then raise exception 'item_not_found'; end if;
  if item.rotation<>0 then raise exception 'furniture_client_update_required'; end if;
  return public.set_item_placement_v2(p_room,p_item,p_area,p_is_placed,p_tile_x,p_tile_y,p_flipped,0::smallint,item.placement_version);
end $$;

-- Table REVOKE alone does not remove column grants from the older migrations.
revoke update on public.items from public,anon,authenticated;
revoke update (is_placed,tile_x,tile_y,flipped,area_id,rotation,placement_version) on public.items from public,anon,authenticated;
revoke insert,update,delete on public.catalog from public,anon,authenticated;
revoke update (allowed_rotations) on public.catalog from public,anon,authenticated;
revoke update (furniture_rotation_enabled,furniture_contract_version) on public.rooms from public,anon,authenticated;
revoke all on function public.furniture_house_policy_guard(),public.furniture_catalog_policy_guard(),
  public.furniture_item_pose_guard() from public,anon,authenticated;
revoke all on function public.set_item_placement_v2(uuid,uuid,uuid,boolean,smallint,smallint,boolean,smallint,integer),
  public.set_item_placement(uuid,uuid,uuid,boolean,smallint,smallint,boolean) from public,anon,authenticated;
grant execute on function public.set_item_placement_v2(uuid,uuid,uuid,boolean,smallint,smallint,boolean,smallint,integer),
  public.set_item_placement(uuid,uuid,uuid,boolean,smallint,smallint,boolean) to authenticated;

notify pgrst,'reload schema';
