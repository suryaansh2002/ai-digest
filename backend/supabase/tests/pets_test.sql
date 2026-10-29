-- Eggs, hatching (server-side weighted random), feeding and hunger, all through the RPCs.
\set ON_ERROR_STOP on
insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000000c1', 'pa@x'), ('00000000-0000-0000-0000-0000000000d1', 'stranger@x');
insert into rooms (id, name, invite_code, timezone, coins, created_by)
  values ('00000000-0000-0000-0000-0000000000e1', 'P', 'PPPPPP', 'UTC', 1000, '00000000-0000-0000-0000-0000000000c1');
insert into room_members values ('00000000-0000-0000-0000-0000000000e1', '00000000-0000-0000-0000-0000000000c1');
update pet_species set hatchable = true;

set role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000c1', false);
-- An egg costs 50 and is not ready yet
create temp table egg1 as select * from public.buy_egg('00000000-0000-0000-0000-0000000000e1');
grant all on egg1 to authenticated;
do $$ begin
  assert (select coins from rooms where id = '00000000-0000-0000-0000-0000000000e1') = 950, 'egg price';
  begin perform public.hatch_egg((select id from egg1)); raise exception 'hatched too early';
  exception when others then if sqlerrm <> 'egg is not ready yet' then raise; end if; end;
end $$;

reset role;
update eggs set hatches_at = now() - interval '1 minute';
set role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000c1', false);

-- A stranger can't hatch someone else's egg
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000d1', false);
do $$ begin
  begin perform public.hatch_egg((select id from egg1)); raise exception 'stranger hatched';
  exception when others then if sqlerrm <> 'not a member' then raise; end if; end;
end $$;
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000c1', false);

create temp table pet1 as select * from public.hatch_egg((select id from egg1));
grant all on pet1 to authenticated;
do $$ begin
  assert (select species_key from pet1) in (select key from pet_species), 'unknown species';
  assert (select fullness from pet1) = 100;
  begin perform public.hatch_egg((select id from egg1)); raise exception 'hatched twice';
  exception when others then if sqlerrm <> 'already hatched' then raise; end if; end;
end $$;

-- Feeding: needs an unplaced food item; hunger decays ~4/hour before the food is added
reset role;
update pets set fullness = 40, last_fed_at = now() - interval '5 hours' where id = (select id from pet1);
set role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000c1', false);
create temp table food1 as select * from public.buy_item('00000000-0000-0000-0000-0000000000e1', 'food_berries');
grant all on food1 to authenticated;
do $$ declare p public.pets; begin
  p := public.feed_pet((select id from pet1), (select id from food1));
  assert p.fullness = 20 + 25, 'decayed 40 -> 20, then +25 berries: got ' || p.fullness;
  assert not exists (select 1 from items where id = (select id from food1)), 'food should be used up';
  begin perform public.feed_pet((select id from pet1), (select id from food1)); raise exception 'fed with nothing';
  exception when others then if sqlerrm <> 'food item not available' then raise; end if; end;
end $$;
-- Furniture is not food
create temp table sofa as select * from public.buy_item('00000000-0000-0000-0000-0000000000e1', 'stool');
grant all on sofa to authenticated;
do $$ begin
  begin perform public.feed_pet((select id from pet1), (select id from sofa)); raise exception 'fed a stool';
  exception when others then if sqlerrm <> 'that item is not food' then raise; end if; end;
end $$;

-- Weighted: over many hatches only hatchable species appear and the rare ones are rarer
reset role;
update pet_species set hatchable = false where key = 'fox';
do $$ declare i int; sp text; n_fox int := 0; n_common int := 0; n_rare int := 0; begin
  for i in 1..600 loop
    insert into eggs(room_id, hatches_at) values ('00000000-0000-0000-0000-0000000000e1', now() - interval '1 second');
  end loop;
  perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000c1', false);
  execute 'set local role authenticated';
  for sp in select (public.hatch_egg(e.id)).species_key from eggs e where not hatched loop
    if sp = 'fox' then n_fox := n_fox + 1; end if;
    if sp in ('squirrel','frog','doe') then n_common := n_common + 1; end if;
    if sp in ('doe_golden','owl_midnight','fox_shadow') then n_rare := n_rare + 1; end if;
  end loop;
  assert n_fox = 0, 'a non-hatchable species hatched';
  assert n_common > n_rare * 3, format('common %s should far exceed rare %s', n_common, n_rare);
end $$;
\echo PET CHECKS PASSED
