-- Issue 22: independent object power/media revisions. Apply atomically.
-- New media objects enter the catalogue in Phase 4; no new purchases here.
do $$ declare columns_found integer; begin
  select count(*) into columns_found from information_schema.columns where table_schema='public' and
    ((table_name='rooms' and column_name='object_contract_version') or
     (table_name='catalog' and column_name in ('object_action','object_media_keys')) or
     (table_name='items' and column_name in ('is_on','media_key','state_version')));
  if columns_found not in (0,6) then raise exception 'partial_object_schema'; end if;
  alter table public.rooms add column if not exists object_contract_version smallint not null default 1;
  alter table public.catalog add column if not exists object_action text not null default 'none';
  alter table public.catalog add column if not exists object_media_keys text[] not null default '{}';
  alter table public.items add column if not exists is_on boolean not null default false;
  alter table public.items add column if not exists media_key text;
  alter table public.items add column if not exists state_version integer not null default 0;
  -- Frozen migration snapshot. Only the first application backfills; later
  -- catalogue definitions and intentionally removed capabilities survive replay.
  if columns_found=0 then
    update public.catalog set object_action='toggle' where key in
     ('lamp_cream','lamp_blue','kitchen_tripod_lamp','lamp_study_tall','lamp_study_compact','lamp_wide_shade','fireplace');
  end if;
end $$;

do $$ begin
  if not exists(select 1 from pg_constraint where conrelid='public.rooms'::regclass and conname='rooms_object_contract_check') then
    alter table public.rooms add constraint rooms_object_contract_check check (object_contract_version=1);
    alter table public.catalog add constraint catalog_object_action_check check (object_action in ('none','toggle','play'));
    alter table public.catalog add constraint catalog_object_media_check check (
      cardinality(object_media_keys)<=8 and array_position(object_media_keys,null) is null and
      (object_action='toggle' or cardinality(object_media_keys)=0));
    alter table public.items add constraint items_object_revision_check check (state_version>=0);
  end if;
end $$;

create or replace function public.object_catalog_guard() returns trigger
language plpgsql security invoker set search_path=pg_catalog as $$
declare k text; begin
  foreach k in array new.object_media_keys loop
    if k !~ '^[a-z][a-z0-9_]{0,31}$' then raise exception 'invalid_object_media_catalog'; end if;
  end loop;
  if cardinality(new.object_media_keys)<>(select count(distinct value) from unnest(new.object_media_keys) value) then
    raise exception 'invalid_object_media_catalog';
  end if;
  if tg_op='UPDATE' and (new.object_action,new.object_media_keys) is distinct from (old.object_action,old.object_media_keys) and
    exists(select 1 from public.items i where i.item_key=old.key and
      ((i.is_on and new.object_action<>'toggle') or (i.media_key is not null and not i.media_key=any(new.object_media_keys)))) then
    raise exception 'object_state_in_use';
  end if;
  return new;
end $$;
create or replace trigger catalog_30_objects before insert or update of object_action,object_media_keys on public.catalog
for each row execute function public.object_catalog_guard();

create or replace function public.object_house_guard() returns trigger
language plpgsql security invoker set search_path=pg_catalog as $$
begin
  if current_user in ('authenticated','anon') then raise exception 'object_contract_is_managed' using errcode='42501'; end if;
  return new;
end $$;
create or replace trigger rooms_30_objects before update of object_contract_version on public.rooms
for each row execute function public.object_house_guard();

-- Runs after area normalization and the existing managed placement revision.
-- Both placement RPC generations, plus trusted maintenance, get atomic OFF on
-- storage/area transfer. Same-area moves keep power; selection is retained.
create or replace function public.object_item_guard() returns trigger
language plpgsql security invoker set search_path=pg_catalog as $$
declare c public.catalog; begin
  if current_user in ('authenticated','anon') then raise exception 'object_state_rpc_required' using errcode='42501'; end if;
  if tg_op='INSERT' then
    if new.state_version<>0 or new.is_on or new.media_key is not null then raise exception 'invalid_initial_object_state'; end if;
  else
    if new.state_version<>old.state_version then raise exception 'object_revision_is_managed'; end if;
    if not new.is_placed or new.area_id is distinct from old.area_id then new.is_on:=false; end if;
  end if;
  select * into c from public.catalog where key=new.item_key for share;
  if new.is_on and (not new.is_placed or c.object_action<>'toggle') then raise exception 'object_not_supported'; end if;
  if new.media_key is not null and not new.media_key=any(c.object_media_keys) then raise exception 'invalid_object_media'; end if;
  if tg_op='UPDATE' and (new.is_on,new.media_key) is distinct from (old.is_on,old.media_key) then
    if old.state_version=2147483647 then raise exception 'object_revision_exhausted'; end if;
    new.state_version:=old.state_version+1;
  end if;
  return new;
end $$;
create or replace trigger items_30_objects before insert or update on public.items
for each row execute function public.object_item_guard();

create or replace function public.set_item_state(
  p_room uuid,p_item uuid,p_is_on boolean,p_media_key text,
  p_expected_state_version integer,p_expected_placement_version integer
) returns public.items language plpgsql security definer set search_path=pg_catalog as $$
declare result public.items; c public.catalog; begin
  if auth.uid() is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  if p_is_on is null or p_expected_state_version is null or p_expected_state_version<0 or
    p_expected_placement_version is null or p_expected_placement_version<0 then raise exception 'invalid_object_state'; end if;
  perform 1 from public.rooms where id=p_room for update;
  select * into result from public.items where id=p_item and room_id=p_room for update;
  if not found then raise exception 'item_not_found'; end if;
  if not result.is_placed then raise exception 'object_not_placed'; end if;
  select * into c from public.catalog where key=result.item_key for share;
  if c.object_action<>'toggle' then raise exception 'object_not_supported'; end if;
  if p_media_key is not null and not p_media_key=any(c.object_media_keys) then raise exception 'invalid_object_media'; end if;
  if result.placement_version<>p_expected_placement_version then raise exception 'item_placement_conflict'; end if;
  if result.state_version<>p_expected_state_version then raise exception 'item_state_conflict'; end if;
  if (result.is_on,result.media_key) is not distinct from (p_is_on,p_media_key) then return result; end if;
  update public.items set is_on=p_is_on,media_key=p_media_key where id=p_item and room_id=p_room returning * into result;
  return result;
end $$;

revoke update (is_on,media_key,state_version) on public.items from public,anon,authenticated;
revoke update (object_action,object_media_keys) on public.catalog from public,anon,authenticated;
revoke update (object_contract_version) on public.rooms from public,anon,authenticated;
revoke all on function public.object_catalog_guard(),public.object_house_guard(),public.object_item_guard() from public,anon,authenticated;
revoke all on function public.set_item_state(uuid,uuid,boolean,text,integer,integer) from public,anon,authenticated;
grant execute on function public.set_item_state(uuid,uuid,boolean,text,integer,integer) to authenticated;
notify pgrst,'reload schema';
