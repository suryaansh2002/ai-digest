\set ON_ERROR_STOP on
begin;
insert into auth.users(id,email) values
 ('27000000-0000-4000-8000-000000000001','object-owner@example.test'),
 ('27000000-0000-4000-8000-000000000002','object-partner@example.test'),
 ('27000000-0000-4000-8000-000000000003','object-outsider@example.test');
do $$ declare k text; begin
  foreach k in array array['is_on','media_key','state_version'] loop
    assert not has_column_privilege('authenticated','public.items',k,'UPDATE');
  end loop;
  assert not has_column_privilege('authenticated','public.catalog','object_action','UPDATE');
  assert not has_column_privilege('authenticated','public.rooms','object_contract_version','UPDATE');
  assert not has_function_privilege('anon','public.set_item_state(uuid,uuid,boolean,text,integer,integer)','EXECUTE');
  assert not has_function_privilege('authenticated','public.object_item_guard()','EXECUTE');
end $$;
set role authenticated;
select set_config('request.jwt.claim.sub','27000000-0000-4000-8000-000000000001',true);
create temp table object_house as select * from public.create_room('Object tests','UTC');
create temp table object_lamp as select * from public.buy_item((select id from object_house),'lamp_cream');
create function pg_temp.expect_object_error(command text, expected text) returns void language plpgsql as $$
begin
  begin execute command;
  exception when others then
    if sqlerrm not like '%'||expected||'%' then raise; end if;
    return;
  end;
  raise exception 'Command unexpectedly succeeded: %',command;
end $$;
do $$ declare h uuid:=(select id from object_house); i public.items; a uuid; saved_coins integer; begin
  select * into i from object_lamp;
  assert i.is_on=false and i.media_key is null and i.state_version=0;
  select id into a from public.areas where room_id=h and template_key='living_room';
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,true,null,0,0)',h,i.id),'object_not_placed');
  i:=public.set_item_placement_v2(h,i.id,a,true,3::smallint,5::smallint,false,0::smallint,0);
  select coins into saved_coins from public.rooms where id=h;
  i:=public.set_item_state(h,i.id,true,null,0,1);
  assert i.is_on and i.state_version=1 and i.placement_version=1;
  i:=public.set_item_state(h,i.id,true,null,1,1);
  assert i.state_version=1,'no-op advanced state';
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,true,null,0,1)',h,i.id),'item_state_conflict');
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,false,null,1,0)',h,i.id),'item_placement_conflict');
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,true,%L,1,1)',h,i.id,'calm'),'invalid_object_media');
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,null,null,1,1)',h,i.id),'invalid_object_state');
  i:=public.set_item_placement_v2(h,i.id,a,true,4::smallint,5::smallint,true,0::smallint,1);
  assert i.is_on and i.state_version=1 and i.placement_version=2,'move lost power';
  -- Old placement writer still gets the same atomic reset on contract-1 houses.
  i:=public.set_item_placement(h,i.id,null,false,null,null,false);
  assert not i.is_on and i.state_version=2 and i.placement_version=3;
  i:=public.set_item_placement_v2(h,i.id,a,true,3::smallint,5::smallint,false,0::smallint,3);
  assert not i.is_on and i.state_version=2;
  assert (select coins=saved_coins from public.rooms where id=h),'state changed wallet';
end $$;
reset role;
update public.rooms set area_expansion_enabled=true where id=(select id from object_house);
insert into public.room_members(room_id,user_id) values
 ((select id from object_house),'27000000-0000-4000-8000-000000000002');
-- The approved production catalogue supplies media entries; the fixture must not overwrite it.
do $$ begin
  assert exists(select 1 from public.catalog where key='tv' and price=120 and purchasable
    and object_action='toggle' and object_media_keys=array['aquarium','scenery','programme']);
  assert exists(select 1 from public.catalog where key='piano' and price=160 and purchasable
    and object_action='play' and object_media_keys='{}');
end $$;
create temp table media_item as with row as (
 insert into public.items(room_id,item_key,is_placed,area_id,tile_x,tile_y)
 select h.id,'tv',true,a.id,7,5 from object_house h join public.areas a on a.room_id=h.id and a.template_key='living_room'
 returning *) select * from row;
create temp table piano_item as with row as (
 insert into public.items(room_id,item_key,is_placed,area_id,tile_x,tile_y)
 select h.id,'piano',true,a.id,9,5 from object_house h join public.areas a on a.room_id=h.id and a.template_key='living_room'
 returning *) select * from row;
grant select on media_item,piano_item to authenticated;
set role authenticated;
select set_config('request.jwt.claim.sub','27000000-0000-4000-8000-000000000002',true);
do $$ declare h uuid:=(select id from object_house); i public.items; kitchen uuid; begin
  -- Partner can use the same shared item.
  select * into i from public.items where id=(select id from object_lamp);
  i:=public.set_item_state(h,i.id,true,null,i.state_version,i.placement_version);
  assert i.is_on;
  select * into i from media_item;
  i:=public.set_item_state(h,i.id,false,'aquarium',0,0);
  assert not i.is_on and i.media_key='aquarium' and i.state_version=1,'selection auto-enabled power';
  i:=public.set_item_state(h,i.id,true,'aquarium',1,0);
  assert i.is_on and i.state_version=2;
  select id into kitchen from public.areas where room_id=h and template_key='kitchen';
  i:=public.set_item_placement_v2(h,i.id,kitchen,true,7::smallint,5::smallint,false,0::smallint,0);
  assert not i.is_on and i.media_key='aquarium' and i.state_version=3 and i.placement_version=1;
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,true,%L,3,1)',h,i.id,'calm'),'invalid_object_media');
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,true,null,0,0)',h,(select id from piano_item)),'object_not_supported');
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,true,null,0,0)',h,
    (select id from public.items where room_id=h and item_key not in ('tv','piano','lamp_cream') limit 1)),'object_not_supported');
  -- No authenticated identity is not a member, even with the authenticated role.
  perform set_config('request.jwt.claim.sub','',true);
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,false,null,3,1)',h,i.id),'not a member');
end $$;
reset role;
-- The catalogue cannot remove a media choice already retained by an OFF item.
select pg_temp.expect_object_error('update public.catalog set object_media_keys=array[''scenery''] where key=''tv''','object_state_in_use');
select pg_temp.expect_object_error('update public.catalog set object_media_keys=array[''bad/url''] where key=''tv''','invalid_object_media_catalog');
select pg_temp.expect_object_error('update public.catalog set object_media_keys=array[''scenery'',''scenery''] where key=''tv''','invalid_object_media_catalog');
select pg_temp.expect_object_error('update public.items set state_version=99 where id=(select id from media_item)','object_revision_is_managed');
grant update(is_on,media_key,state_version) on public.items to authenticated;
set role authenticated;
select set_config('request.jwt.claim.sub','27000000-0000-4000-8000-000000000001',true);
do $$ begin
  begin update public.items set is_on=true where id=(select id from object_lamp);
    raise exception 'direct write accepted';
  exception when others then
    if sqlstate<>'42501' and sqlerrm not in ('area_client_update_required','furniture_placement_rpc_required','object_state_rpc_required') then raise; end if;
  end;
end $$;
reset role;
revoke update(is_on,media_key,state_version) on public.items from authenticated;
set role authenticated;
select set_config('request.jwt.claim.sub','27000000-0000-4000-8000-000000000003',true);
do $$ declare h uuid:=(select id from object_house); begin
  assert not exists(select 1 from public.items where room_id=h),'outsider read items';
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,true,null,0,0)',h,(select id from object_lamp)),'not a member');
end $$;
create temp table outsider_house as select * from public.create_room('Other house','UTC');
select pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,true,null,0,0)',
 (select id from outsider_house),(select id from object_lamp)),'item_not_found');
reset role;
-- Exhaustion is a rollback, never wrap-around. Only test setup disables the guard.
set constraints all immediate;
alter table public.items disable trigger items_30_objects;
update public.items set state_version=2147483647 where id=(select id from media_item);
alter table public.items enable trigger items_30_objects;
set role authenticated;
select set_config('request.jwt.claim.sub','27000000-0000-4000-8000-000000000001',true);
select pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,true,%L,2147483647,1)',
 (select id from object_house),(select id from media_item),'aquarium'),'object_revision_exhausted');
do $$ declare h uuid:=(select id from object_house); i public.items; refund integer; begin
  select * into i from public.items where id=(select id from object_lamp);
  i:=public.set_item_placement_v2(h,i.id,null,false,null,null,false,0::smallint,i.placement_version);
  assert not i.is_on;
  refund:=public.sell_item(h,i.id);
  assert refund=25 and not exists(select 1 from public.items where id=i.id);
  perform pg_temp.expect_object_error(format('select public.set_item_state(%L,%L,true,null,0,0)',h,i.id),'item_not_found');
end $$;
reset role;
set role anon;
do $$ begin
  begin perform public.set_item_state(null,null,false,null,0,0); raise exception 'anonymous execute accepted';
  exception when insufficient_privilege then null; end;
end $$;
reset role;
rollback;
\echo 'OBJECT STATE TESTS PASSED'
