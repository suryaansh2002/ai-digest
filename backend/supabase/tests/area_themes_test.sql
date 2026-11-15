-- Column privileges and trigger/RPC boundaries. Real JWT/concurrency lives in integration.
\set ON_ERROR_STOP on
begin;
insert into auth.users(id,email) values
 ('22000000-0000-4000-8000-000000000001','theme-owner@example.test'),
 ('22000000-0000-4000-8000-000000000002','theme-outsider@example.test');
do $$ begin
  assert not has_column_privilege('authenticated','public.areas','wall_key','UPDATE');
  assert not has_column_privilege('authenticated','public.areas','floor_key','UPDATE');
  assert not has_column_privilege('authenticated','public.areas','theme_revision','UPDATE');
  assert not has_column_privilege('authenticated','public.rooms','area_theme_contract_version','UPDATE');
  assert not has_function_privilege('anon','public.set_area_theme(uuid,uuid,text,text,integer)','EXECUTE');
  assert not has_function_privilege('authenticated','public.validate_area_theme(text,text)','EXECUTE');
end $$;
set role authenticated;
select set_config('request.jwt.claim.sub','22000000-0000-4000-8000-000000000001',true);
create temp table theme_house as select * from public.create_room('Theme house','UTC');
do $$ declare rid uuid:=(select id from theme_house); a public.areas; coins_before integer;
begin
  assert (select count(*)=4 from public.areas where room_id=rid);
  assert (select area_theme_contract_version=1 from public.rooms where id=rid);
  assert not exists(select 1 from public.areas where room_id=rid and
    (wall_key<>'wall_default' or floor_key<>'floor_default' or theme_revision<>0));
  select coins into coins_before from public.rooms where id=rid;
  select * into a from public.areas where room_id=rid and template_key='living_room';
  a:=public.set_area_theme(rid,a.id,'wall_mint','floor_grey',0);
  assert a.theme_revision=1;
  assert (select wall_key='wall_mint' and floor_key='floor_grey' from public.rooms where id=rid);
  a:=public.set_area_theme(rid,a.id,'wall_mint','floor_grey',1);
  assert a.theme_revision=1,'no-op advanced revision';
  update public.rooms set floor_key='floor_brick' where id=rid;
  select * into a from public.areas where id=a.id;
  assert a.wall_key='wall_mint' and a.floor_key='floor_brick' and a.theme_revision=2;
  begin perform public.set_area_theme(rid,a.id,'wall_wood','floor_default',1);
    raise exception 'stale save accepted';
  exception when others then if sqlerrm<>'area_theme_conflict' then raise; end if; end;
  begin perform public.set_area_theme(rid,a.id,'stool','floor_default',2);
    raise exception 'wrong key kind accepted';
  exception when others then if sqlerrm<>'invalid_area_wall' then raise; end if; end;
  begin perform public.set_area_theme(rid,a.id,'wall_default',null,2);
    raise exception 'null floor accepted';
  exception when others then if sqlerrm<>'invalid_area_floor' then raise; end if; end;
  assert (select coins=coins_before from public.rooms where id=rid);
end $$;
reset role;
-- Even an accidental grant cannot impersonate the privileged RPC caller.
grant update (wall_key) on public.areas to authenticated;
set role authenticated;
do $$ begin
  begin update public.areas set wall_key='wall_yellow' where room_id=(select id from theme_house);
    raise exception 'direct theme write accepted';
  exception when insufficient_privilege then null; end;
end $$;
reset role;
revoke update (wall_key) on public.areas from authenticated;
set role authenticated;
select set_config('request.jwt.claim.sub','22000000-0000-4000-8000-000000000002',true);
do $$ declare rid uuid:=(select id from theme_house); begin
  assert not exists(select 1 from public.areas where room_id=rid);
  begin perform public.set_area_theme(rid,gen_random_uuid(),'wall_default','floor_default',0);
    raise exception 'outsider accepted';
  exception when others then if sqlerrm<>'not a member' then raise; end if; end;
end $$;
reset role;
rollback;
\echo 'AREA THEME TESTS PASSED'
