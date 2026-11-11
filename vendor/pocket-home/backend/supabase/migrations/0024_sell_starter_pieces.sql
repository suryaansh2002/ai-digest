-- Selling the free starter pieces too (issue #95). They were free, so they have no price paid; instead a
-- starter piece (paid 0, a catalogue starter with a Shop price) sells back for its full Shop price, a fixed
-- refund with no depreciation. Bought pieces keep the rule from 0023. Pieces with no price
-- paid and no Shop price (anything else free) still cannot be sold. The Shop prices themselves come from the
-- catalogue seed (seed_catalog.sql).
create or replace function public.sell_item(p_room uuid, p_item uuid)
returns integer language plpgsql security definer set search_path = public as $$
declare it public.items; c public.catalog; v_refund integer;
begin
  if auth.uid() is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  perform 1 from rooms where id = p_room for update;
  select * into it from items where id = p_item and room_id = p_room for update;
  if not found then raise exception 'item_not_found'; end if;
  select * into c from catalog where key = it.item_key;
  if c.kind not in ('furniture', 'decor') then raise exception 'item_not_sellable'; end if;
  if it.is_placed then raise exception 'item_must_be_stored'; end if;
  if it.purchase_price > 0 then
    v_refund := public.item_sell_value(it.purchase_price, it.created_at, now());
  elsif c.starter and c.price > 0 then
    v_refund := c.price;
  else
    raise exception 'item_not_sellable';
  end if;
  delete from items where id = p_item;
  update rooms set coins = coins + v_refund where id = p_room;
  return v_refund;
end $$;

revoke execute on function public.sell_item(uuid, uuid) from public, anon;
grant execute on function public.sell_item(uuid, uuid) to authenticated;

notify pgrst, 'reload schema';
