-- Selling furniture back (0023): what was paid is remembered, starter pieces are never worth coins,
-- the refund follows the one-week rule, and a sale is atomic and members-only.
\set ON_ERROR_STOP on
insert into auth.users (id, email) values
  ('5c000000-0000-0000-0000-000000000001', 'sb1@x'),
  ('5c000000-0000-0000-0000-000000000002', 'sb2@x'),
  ('5c000000-0000-0000-0000-000000000003', 'sbstranger@x');

-- The rule itself: full price for the first week, then 1 coin less per full week, never below half the price
-- paid (rounded up).
do $$ declare t timestamptz := '2026-11-08 00:00+00'; begin
  assert public.item_sell_value(100, t - interval '0 days', t) = 100, 'brand new is full price';
  assert public.item_sell_value(100, t - interval '6 days 23 hours', t) = 100, 'inside the first week is full price';
  assert public.item_sell_value(100, t - interval '7 days', t) = 99, 'a full week owned loses 1 coin';
  assert public.item_sell_value(100, t - interval '20 days', t) = 98, 'two full weeks lose 2';
  assert public.item_sell_value(100, t - interval '700 days', t) = 50, 'it bottoms out at half the price paid';
  assert public.item_sell_value(100, t - interval '49 weeks', t) = 51, 'just above the floor it still falls by 1 a week';
  assert public.item_sell_value(15, t - interval '700 days', t) = 8, 'half rounds up, in the player''s favour';
  assert public.item_sell_value(3, t - interval '70 days', t) = 2, 'a cheap item keeps half, rounded up';
  assert public.item_sell_value(1, t - interval '700 days', t) = 1, 'a 1-coin item is never worth 0';
  assert public.item_sell_value(0, t, t) = 0, 'a free piece stays worth nothing';
end $$;

set role authenticated;
select set_config('request.jwt.claim.sub', '5c000000-0000-0000-0000-000000000001', false);
create temp table made as select * from public.create_room('SB', 'UTC');
grant all on made to authenticated;
reset role;
insert into room_members (room_id, user_id) select id, '5c000000-0000-0000-0000-000000000002' from made;

do $$ begin
  assert (select count(*) from items where room_id = (select id from made)) = (select count(*) from catalog where starter),
    'the house starts with its starter pieces';
  assert (select max(purchase_price) from items where room_id = (select id from made)) = 0, 'starter pieces were paid 0';
end $$;

set role authenticated;
select set_config('request.jwt.claim.sub', '5c000000-0000-0000-0000-000000000001', false);
create temp table bought as
  select * from public.buy_item((select id from made), (select key from catalog where kind = 'furniture' and purchasable and price between 20 and 100 order by price limit 1));
grant all on bought to authenticated;
create temp table price as select c.price from catalog c join bought b on b.item_key = c.key;
grant all on price to authenticated;
do $$ begin
  assert (select purchase_price from bought) = (select price from price), 'a purchase remembers what was paid';
  assert (select coins from rooms where id = (select room_id from bought)) = 200 - (select price from price), 'and spent it';
end $$;

-- A placed piece must be stored first, whether it was bought or is a free starter piece.
do $$ declare starter uuid := (select id from items where room_id = (select id from made) and purchase_price = 0 limit 1); begin
  begin perform public.sell_item((select id from made), starter); raise exception 'sold a placed starter piece';
  exception when others then assert sqlerrm = 'item_must_be_stored', 'a placed starter must be stored first: ' || sqlerrm; end;
end $$;
reset role;
update items set is_placed = true, tile_x = 1, tile_y = 6 where id = (select id from bought);
set role authenticated;
select set_config('request.jwt.claim.sub', '5c000000-0000-0000-0000-000000000001', false);
do $$ begin
  begin perform public.sell_item((select id from made), (select id from bought)); raise exception 'sold a placed item';
  exception when others then assert sqlerrm = 'item_must_be_stored', 'a placed item must be stored first: ' || sqlerrm; end;
end $$;
reset role;
update items set is_placed = false, tile_x = null, tile_y = null where id = (select id from bought);

-- A stranger cannot sell it; a member can, for the full price, and then it is gone.
set role authenticated;
select set_config('request.jwt.claim.sub', '5c000000-0000-0000-0000-000000000003', false);
do $$ begin
  begin perform public.sell_item((select id from made), (select id from bought)); raise exception 'a stranger sold it';
  exception when others then assert sqlerrm = 'not a member', 'a stranger is refused: ' || sqlerrm; end;
end $$;
select set_config('request.jwt.claim.sub', '5c000000-0000-0000-0000-000000000002', false);
create temp table refund as select public.sell_item((select id from made), (select id from bought)) as coins;
grant all on refund to authenticated;
do $$ begin
  assert (select coins from refund) = (select price from price), 'a fresh sale returns the full price';
  assert (select coins from rooms where id = (select id from made)) = 200, 'the coins are back in the shared wallet';
  assert not exists (select 1 from items where id = (select id from bought)), 'the item is gone';
  -- A retry, or the other person tapping at the same moment, changes nothing.
  begin perform public.sell_item((select id from made), (select id from bought)); raise exception 'sold twice';
  exception when others then assert sqlerrm = 'item_not_found', 'a second sale finds nothing: ' || sqlerrm; end;
  assert (select coins from rooms where id = (select id from made)) = 200, 'and pays nothing';
end $$;

-- An older purchase is worth a little less: three full weeks owned loses 3 coins.
create temp table older as
  select * from public.buy_item((select id from made), (select item_key from bought));
grant all on older to authenticated;
reset role;
update items set created_at = now() - interval '22 days' where id = (select id from older);
set role authenticated;
select set_config('request.jwt.claim.sub', '5c000000-0000-0000-0000-000000000001', false);
do $$ begin
  assert public.sell_item((select id from made), (select id from older)) = (select price from price) - 3, 'an older piece returns slightly less';
  assert (select coins from rooms where id = (select id from made)) = 200 - 3, 'and only that much arrives';
end $$;

-- Walls, floors and food are not sold back, and a signed-in user cannot change what was paid.
reset role;
insert into items (room_id, item_key, purchase_price) values ((select id from made), (select key from catalog where kind = 'food' and purchasable limit 1), 5);
set role authenticated;
select set_config('request.jwt.claim.sub', '5c000000-0000-0000-0000-000000000001', false);
do $$ begin
  begin perform public.sell_item((select id from made), (select id from items where room_id = (select id from made) and purchase_price = 5)); raise exception 'sold food';
  exception when others then assert sqlerrm = 'item_not_sellable', 'food is not sold back: ' || sqlerrm; end;
  begin update items set purchase_price = 999 where room_id = (select id from made); raise exception 'changed the price paid';
  exception when insufficient_privilege then null; end;
end $$;

-- A free starter piece (stored) sells for its full Shop price, once; a free piece with no Shop price still
-- cannot be sold.
reset role;
update items set is_placed = false, tile_x = null, tile_y = null, area_id = null
  where id = (select id from items where room_id = (select id from made) and item_key = 'table_basic');
update catalog set price = 41 where key = 'table_basic';
set role authenticated;
select set_config('request.jwt.claim.sub', '5c000000-0000-0000-0000-000000000001', false);
create temp table starter_refund as
  select public.sell_item((select id from made), (select id from items where room_id = (select id from made) and item_key = 'table_basic')) as coins;
grant all on starter_refund to authenticated;
do $$ declare before_coins integer; begin
  assert (select coins from starter_refund) = 41, 'a starter piece pays its full Shop price';
  assert not exists (select 1 from items where room_id = (select id from made) and item_key = 'table_basic'), 'the starter piece is gone';
end $$;
reset role;
update catalog set price = 0 where key = 'plant_basic';
update items set is_placed = false, tile_x = null, tile_y = null, area_id = null
  where id = (select id from items where room_id = (select id from made) and item_key = 'plant_basic');
set role authenticated;
select set_config('request.jwt.claim.sub', '5c000000-0000-0000-0000-000000000001', false);
do $$ begin
  begin perform public.sell_item((select id from made), (select id from items where room_id = (select id from made) and item_key = 'plant_basic')); raise exception 'sold a free piece with no price';
  exception when others then assert sqlerrm = 'item_not_sellable', 'a free piece with no Shop price stays unsellable: ' || sqlerrm; end;
end $$;
reset role;
