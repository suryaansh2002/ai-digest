-- Database invariants, independent of frontend collision/rendering checks.
\set ON_ERROR_STOP on
begin;
insert into auth.users(id,email) values
 ('21000000-0000-4000-8000-000000000001','pose-owner@example.test'),
 ('21000000-0000-4000-8000-000000000002','pose-outsider@example.test');
insert into public.catalog(key,kind,name,price,purchasable,allowed_rotations)
 values('sql_rotation_probe','furniture','SQL-only pose probe',20,true,array[0,90,180,270]::smallint[]);

do $$ declare invalid smallint[]; begin
  for invalid in select value from (values
    ('{}'::smallint[]), ('{90}'::smallint[]), ('{0,45}'::smallint[]),
    ('{0,90,90}'::smallint[]), ('{0,270,90}'::smallint[]), ('{0,NULL}'::smallint[]),
    ('{{0,90}}'::smallint[]), ('[0:1]={0,90}'::smallint[])
  ) v(value) loop
    begin update public.catalog set allowed_rotations=invalid where key='sql_rotation_probe';
      raise exception 'malformed angles accepted';
    exception when check_violation then null; end;
  end loop;
  assert not has_column_privilege('authenticated','public.items','rotation','UPDATE');
  assert not has_column_privilege('authenticated','public.items','placement_version','UPDATE');
  assert not has_column_privilege('authenticated','public.items','area_id','UPDATE');
  assert not has_column_privilege('authenticated','public.items','tile_x','UPDATE');
  assert not has_column_privilege('authenticated','public.rooms','furniture_contract_version','UPDATE');
  assert not has_table_privilege('authenticated','public.catalog','UPDATE');
end $$;

set role authenticated;
select set_config('request.jwt.claim.sub','21000000-0000-4000-8000-000000000001',true);
create temp table pose_home as select * from public.create_room('Pose home','UTC');
create temp table pose_item as select * from public.buy_item((select id from pose_home),'sql_rotation_probe');
do $$ declare rid uuid:=(select id from pose_home); item public.items; area uuid;
begin
  assert (select furniture_contract_version=1 and not furniture_rotation_enabled from public.rooms where id=rid);
  assert not exists(select 1 from public.items where room_id=rid and (rotation<>0 or placement_version<>0));
  assert (select not is_placed and rotation=0 and placement_version=0 from pose_item);
  area:=(select id from public.areas where room_id=rid and template_key='living_room');
  item:=public.set_item_placement(rid,(select id from pose_item),area,true,2::smallint,4::smallint,true);
  assert item.rotation=0 and item.placement_version=1 and item.flipped;
  item:=public.set_item_placement_v2(rid,item.id,area,true,2::smallint,4::smallint,true,0::smallint,1);
  assert item.placement_version=1, 'no-op changed version';
  begin perform public.set_item_placement_v2(rid,item.id,area,true,3::smallint,4::smallint,true,0::smallint,0);
    raise exception 'stale version allowed';
  exception when others then if sqlerrm<>'item_placement_conflict' then raise; end if; end;
  begin perform public.set_item_placement_v2(rid,item.id,area,true,2::smallint,4::smallint,true,90::smallint,1);
    raise exception 'off rotation allowed';
  exception when others then if sqlerrm<>'furniture_rotation_not_enabled' then raise; end if; end;
  begin perform public.set_item_placement_v2(rid,item.id,null,false,2::smallint,null,false,0::smallint,1);
    raise exception 'stored coordinates allowed';
  exception when others then if sqlerrm<>'invalid_item_placement' then raise; end if; end;
  begin update public.items set flipped=false where id=item.id; raise exception 'direct update allowed';
  exception when insufficient_privilege then null; end;
end $$;

select set_config('request.jwt.claim.sub','21000000-0000-4000-8000-000000000002',true);
do $$ begin
  begin perform public.set_item_placement_v2((select id from pose_home),(select id from pose_item),null,false,null,null,false,0::smallint,1);
    raise exception 'outsider saved';
  exception when others then if sqlerrm<>'not a member' then raise; end if; end;
end $$;
reset role;
-- Defence in depth: even an accidental future column grant must not bypass
-- the RPC. A client-controlled setting is not definer identity.
grant update (flipped) on public.items to authenticated;
set role authenticated;
select set_config('request.jwt.claim.sub','21000000-0000-4000-8000-000000000001',true);
select set_config('pocket.furniture_rpc','true',true);
do $$ declare item public.items; begin
  select * into item from public.items where id=(select id from pose_item);
  begin update public.items set flipped=not item.flipped where id=item.id;
    raise exception 'reopened grant bypassed the RPC';
  exception when insufficient_privilege then
    if sqlerrm<>'furniture_placement_rpc_required' then raise; end if;
  end;
  assert (select flipped=item.flipped and placement_version=item.placement_version from public.items where id=item.id);
end $$;
reset role;
revoke update (flipped) on public.items from authenticated;
do $$ begin
  begin update public.rooms set furniture_rotation_enabled=true where id=(select id from pose_home);
    raise exception 'activation without contract allowed';
  exception when check_violation then null; end;
end $$;
update public.rooms set furniture_contract_version=2,furniture_rotation_enabled=true where id=(select id from pose_home);
set role authenticated;
select set_config('request.jwt.claim.sub','21000000-0000-4000-8000-000000000001',true);
do $$ declare item public.items; begin
  select * into item from public.items where id=(select id from pose_item);
  item:=public.set_item_placement_v2(item.room_id,item.id,item.area_id,true,2::smallint,4::smallint,true,90::smallint,item.placement_version);
  assert item.rotation=90 and item.flipped and item.placement_version=2;
  begin perform public.set_item_placement(item.room_id,item.id,item.area_id,true,2::smallint,4::smallint,false);
    raise exception 'old contract allowed';
  exception when others then if sqlerrm<>'furniture_client_update_required' then raise; end if; end;
  begin perform public.set_item_placement_v2(item.room_id,item.id,item.area_id,true,2::smallint,4::smallint,true,45::smallint,2);
    raise exception 'invalid angle allowed';
  exception when others then if sqlerrm<>'unsupported_item_rotation' then raise; end if; end;
end $$;
reset role;
do $$ begin
  begin update public.catalog set allowed_rotations=array[0]::smallint[] where key='sql_rotation_probe';
    raise exception 'used facing removed';
  exception when others then if sqlerrm<>'furniture_rotation_in_use' then raise; end if; end;
end $$;
update public.rooms set furniture_rotation_enabled=false where id=(select id from pose_home);
do $$ begin
  begin update public.rooms set furniture_contract_version=1 where id=(select id from pose_home);
    raise exception 'contract downgrade allowed';
  exception when others then if sqlerrm<>'furniture_contract_downgrade' then raise; end if; end;
end $$;
set role authenticated;
do $$ declare item public.items; area uuid; begin
  select * into item from public.items where id=(select id from pose_item);
  area:=item.area_id;
  item:=public.set_item_placement_v2(item.room_id,item.id,area,true,3::smallint,4::smallint,false,90::smallint,2);
  assert item.rotation=90 and not item.flipped and item.placement_version=3;
  item:=public.set_item_placement_v2(item.room_id,item.id,null,false,null,null,false,90::smallint,3);
  assert item.area_id is null and item.tile_x is null and item.tile_y is null and item.rotation=90 and item.placement_version=4;
  item:=public.set_item_placement_v2(item.room_id,item.id,area,true,4::smallint,5::smallint,true,90::smallint,4);
  assert item.id=(select id from pose_item) and item.rotation=90 and item.placement_version=5;
  begin perform public.set_item_placement_v2(item.room_id,item.id,area,true,4::smallint,5::smallint,true,180::smallint,5);
    raise exception 'paused angle change allowed';
  exception when others then if sqlerrm<>'furniture_rotation_not_enabled' then raise; end if; end;
  assert (select coins from public.rooms where id=item.room_id)=180;
  assert (select count(*) from public.items where room_id=item.room_id)=5;
end $$;
reset role;
-- Trusted maintenance still advances the server version; assigning it is rejected.
update public.items set tile_x=5 where id=(select id from pose_item);
do $$ begin
  assert (select placement_version from public.items where id=(select id from pose_item))=6;
  begin update public.items set placement_version=500 where id=(select id from pose_item);
    raise exception 'assigned server version';
  exception when others then if sqlerrm<>'furniture_version_is_managed' then raise; end if; end;
end $$;
-- Isolated corruption fixture to exercise safe exhaustion (never wraps or resets).
set constraints all immediate;
alter table public.items disable trigger items_20_furniture_pose;
update public.items set placement_version=2147483647 where id=(select id from pose_item);
alter table public.items enable trigger items_20_furniture_pose;
set role authenticated;
do $$ declare item public.items; begin
  select * into item from public.items where id=(select id from pose_item);
  begin perform public.set_item_placement_v2(item.room_id,item.id,item.area_id,true,6::smallint,5::smallint,true,90::smallint,2147483647);
    raise exception 'version wrapped';
  exception when others then if sqlerrm<>'furniture_version_exhausted' then raise; end if; end;
  assert (select tile_x=5 and placement_version=2147483647 from public.items where id=item.id);
end $$;
reset role;
set constraints all immediate;
rollback;
\echo FURNITURE ROTATION CONTRACT CHECKS PASSED
