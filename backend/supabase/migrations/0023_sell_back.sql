-- Selling furniture back to the store (issue #89).
-- Each item remembers what was paid for it, so the free starter pieces (paid 0) can never be a source of
-- coins and a later price change cannot change a refund. Coins only ever move on the server, and a sale
-- is one atomic step: the stored item goes and the refund arrives together.
alter table public.items add column if not exists purchase_price integer not null default 0 check (purchase_price >= 0);

-- Existing furniture and decor: everything that is not a starter piece was bought at the catalogue price.
-- Starter pieces are created in the same transaction as the house, so they share its creation time.
update public.items i set purchase_price = c.price
  from public.catalog c, public.rooms r
 where c.key = i.item_key and r.id = i.room_id and c.kind in ('furniture', 'decor')
   and not (c.starter and i.created_at = r.created_at);

-- A sale deletes the row. Realtime can only deliver a deleted row to a room's subscribers (whose filter is
-- the room) when the old row is complete, so the other person's screen drops it straight away.
alter table public.items replica identity full;

create or replace function public.buy_item(p_room uuid, p_item_key text)
returns public.items language plpgsql security definer set search_path = public as $$
declare v_price int; it public.items;
begin
  if not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  select c.price into v_price from catalog c
    where c.key = p_item_key and c.purchasable and c.kind <> 'egg';
  if v_price is null then raise exception 'item not available'; end if;
  update rooms set coins = coins - v_price where id = p_room and coins >= v_price;
  if not found then raise exception 'not enough coins'; end if;
  insert into items (room_id, item_key, purchase_price) values (p_room, p_item_key, v_price) returning * into it;
  return it;
end $$;

-- What a sale returns: the full price during the first week after buying, then 1 coin less for every
-- further full week owned, but never less than half of what was paid (rounded up, in the player's favour).
-- The client shows the same figure before confirming.
create or replace function public.item_sell_value(p_price integer, p_bought timestamptz, p_now timestamptz)
returns integer language sql immutable set search_path = pg_catalog as $$
  select greatest((p_price + 1) / 2, p_price - floor(extract(epoch from (p_now - p_bought)) / 604800)::integer)
$$;

-- Sells one stored piece of furniture or decor back. Lock order is the app-wide one: house, then item.
-- A retry or a second tap by the other person finds the item gone and changes nothing.
create or replace function public.sell_item(p_room uuid, p_item uuid)
returns integer language plpgsql security definer set search_path = public as $$
declare it public.items; c public.catalog; v_refund integer;
begin
  if auth.uid() is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  perform 1 from rooms where id = p_room for update;
  select * into it from items where id = p_item and room_id = p_room for update;
  if not found then raise exception 'item_not_found'; end if;
  select * into c from catalog where key = it.item_key;
  if c.kind not in ('furniture', 'decor') or it.purchase_price <= 0 then raise exception 'item_not_sellable'; end if;
  if it.is_placed then raise exception 'item_must_be_stored'; end if;
  v_refund := public.item_sell_value(it.purchase_price, it.created_at, now());
  delete from items where id = p_item;
  update rooms set coins = coins + v_refund where id = p_room;
  return v_refund;
end $$;

revoke all on function public.item_sell_value(integer, timestamptz, timestamptz) from public, anon;
grant execute on function public.item_sell_value(integer, timestamptz, timestamptz) to authenticated;
revoke execute on function public.sell_item(uuid, uuid) from public, anon;
grant execute on function public.sell_item(uuid, uuid) to authenticated;

notify pgrst, 'reload schema';
