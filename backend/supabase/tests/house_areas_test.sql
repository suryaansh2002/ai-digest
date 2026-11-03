-- Real SQL constraints/RPCs on the scratch schema. HTTP/RLS coverage is in integration.
\set ON_ERROR_STOP on
begin;
do $$ begin
  assert public.area_price(200,1)=200;
  assert public.area_price(200,2)=400;
  assert public.area_price(200,3)=600;
  assert public.area_price(200,4)=1000;
  begin perform public.area_price(2147483647,2); raise exception 'overflow allowed';
  exception when others then if sqlerrm<>'area_price_overflow' then raise; end if; end;
end $$;

insert into auth.users(id,email) values
  ('11000000-0000-4000-8000-000000000001','house-owner@example.test'),
  ('11000000-0000-4000-8000-000000000002','house-partner@example.test'),
  ('11000000-0000-4000-8000-000000000003','house-outsider@example.test');
set role authenticated;
select set_config('request.jwt.claim.sub','11000000-0000-4000-8000-000000000001',true);
create temp table area_home as select * from public.create_room('SQL cottage','UTC');
do $$ begin
  assert (select count(*) from public.areas)=4;
  assert (select count(*) from public.items where area_id is not null)=4;
  assert (select coins from public.rooms)=200;
  assert (public.get_area_quote((select id from area_home),'bedroom')->>'status')='area_expansion_not_enabled';
end $$;
select set_config('request.jwt.claim.sub','11000000-0000-4000-8000-000000000002',true);
select public.join_room((select invite_code from area_home));
reset role;
update public.rooms set area_expansion_enabled=true,coins=1000 where id=(select id from area_home);
set role authenticated;
do $$ declare q jsonb; receipt public.area_purchases; again public.area_purchases; request uuid:=gen_random_uuid(); begin
  q:=public.get_area_quote((select id from area_home),'bedroom');
  receipt:=public.buy_area((select id from area_home),'bedroom','Guest room',request,
    (q->>'price')::integer,(q->>'purchase_ordinal')::integer,(q->>'pricing_version')::integer,
    q->>'house_type_key',(q->>'house_type_version')::integer);
  again:=public.buy_area((select id from area_home),'bedroom','Guest room',request,
    (q->>'price')::integer,(q->>'purchase_ordinal')::integer,(q->>'pricing_version')::integer,
    q->>'house_type_key',(q->>'house_type_version')::integer);
  assert receipt.id=again.id and receipt.coins_paid=200;
  assert (select coins from public.rooms)=800;
  assert (select count(*) from public.areas)=5;
  assert (public.get_area_quote((select id from area_home),'bedroom')->>'price')::integer=400;
  assert (public.get_area_quote((select id from area_home),'bathroom')->>'price')::integer=200;
  assert (public.get_area_quote((select id from area_home),'kitchen')->>'status')='area_template_limit';
  begin update public.items set flipped=true; raise exception 'old direct edit allowed';
  exception when others then if sqlerrm<>'area_client_update_required' then raise; end if; end;
  perform public.set_item_placement((select id from area_home),
    (select id from public.items order by id limit 1),receipt.area_id,true,2::smallint,4::smallint,true);
  assert (select count(*) from public.items where area_id=receipt.area_id)=1;
end $$;
select set_config('request.jwt.claim.sub','11000000-0000-4000-8000-000000000003',true);
do $$ begin
  assert (select count(*) from public.areas)=0;
  assert (select count(*) from public.area_purchases)=0;
  begin perform public.get_area_quote((select id from area_home),'bedroom'); raise exception 'outsider quoted';
  exception when others then if sqlerrm<>'not a member' then raise; end if; end;
end $$;
reset role;
set constraints all immediate;
rollback;
\echo HOUSE AREA CHECKS PASSED
