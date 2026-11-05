-- New room-art purchases use the ordinary server-priced RPC and shared inventory.
\set ON_ERROR_STOP on
begin;
insert into auth.users(id,email) values
  ('12000000-0000-4000-8000-000000000001','art-owner@example.test'),
  ('12000000-0000-4000-8000-000000000002','art-outsider@example.test');
set role authenticated;
select set_config('request.jwt.claim.sub','12000000-0000-4000-8000-000000000001',true);
create temp table art_home as select * from public.create_room('Art house','UTC');
-- Enable the existing area-aware flow in this disposable fixture.
reset role;
update public.rooms set area_expansion_enabled=true where id=(select id from art_home);
set role authenticated;

do $$ declare rid uuid := (select id from art_home); fridge public.items; desk public.items; kitchen uuid;
begin
  assert (select count(*) from public.items where room_id=rid)=4, 'new artwork was granted free';
  assert (select coins from public.rooms where id=rid)=200, 'starter wallet changed';
  assert (select count(*) from public.catalog where key in
    ('kitchen_fridge','counter_microwave','bathroom_bath','study_desk','rug_midnight_woven','kitchen_cupboard_cream')
    and purchasable and not starter)=6, 'selected items unavailable or free starters';
  fridge:=public.buy_item(rid,'kitchen_fridge');
  assert fridge.item_key='kitchen_fridge' and not fridge.is_placed and fridge.area_id is null;
  assert (select coins from public.rooms where id=rid)=60, 'fridge must cost 140';
  begin perform public.buy_item(rid,'kitchen_fridge'); raise exception 'unaffordable fridge bought';
  exception when others then if sqlerrm<>'not enough coins' then raise; end if; end;
  assert (select count(*) from public.items where room_id=rid)=5, 'failed buy created an item';
  assert (select coins from public.rooms where id=rid)=60, 'failed buy debited wallet';
  desk:=public.buy_item(rid,'study_desk');
  assert desk.item_key='study_desk' and not desk.is_placed;
  assert (select coins from public.rooms where id=rid)=5, 'original-sheet study desk must cost 55';
  kitchen:=(select id from public.areas where room_id=rid and template_key='kitchen');
  perform public.set_item_placement(rid,fridge.id,kitchen,true,3::smallint,7::smallint,false);
  assert (select area_id=kitchen and is_placed and tile_x=3 and tile_y=7
    from public.items where id=fridge.id), 'new item not saved to kitchen';
end $$;

select set_config('request.jwt.claim.sub','12000000-0000-4000-8000-000000000002',true);
do $$ begin
  begin perform public.buy_item((select id from art_home),'study_chair'); raise exception 'outsider bought';
  exception when others then if sqlerrm<>'not a member' then raise; end if; end;
end $$;
reset role;
set constraints all immediate;
rollback;
\echo ROOM ART CATALOGUE CHECKS PASSED
