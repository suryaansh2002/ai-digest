-- Expandable houses: typed starter layouts, finite caps and retry-safe purchases.
-- Apply the whole file in ONE transaction (CLI / scratch runner already do this).
-- Expansion stays off until the area-aware client and update gate are released.

create table if not exists public.area_templates (
  key text primary key check (key ~ '^[a-z][a-z0-9_]*$'),
  name text not null check (char_length(btrim(name)) between 1 and 40),
  base_price integer not null check (base_price > 0),
  pricing_version integer not null default 1 check (pricing_version > 0),
  purchasable boolean not null default false,
  display_order integer not null default 0
);
insert into public.area_templates (key, name, base_price, purchasable, display_order)
values ('living_room', 'Living room', 200, true, 0), ('kitchen', 'Kitchen', 200, true, 1),
       ('bedroom', 'Bedroom', 200, true, 2), ('bathroom', 'Bathroom', 200, true, 3)
on conflict (key) do nothing;

create table if not exists public.house_types (
  key text not null check (key ~ '^[a-z][a-z0-9_]*$'),
  version integer not null check (version > 0),
  name text not null check (char_length(btrim(name)) between 1 and 60),
  max_total_rooms integer not null check (max_total_rooms > 0),
  published_at timestamptz,
  primary key (key, version)
);
insert into public.house_types (key, version, name, max_total_rooms)
select 'starter_cottage', 1, 'Starter cottage', 6
where not exists (select 1 from public.house_types where key='starter_cottage' and version=1);

create table if not exists public.house_type_rooms (
  house_type_key text not null,
  house_type_version integer not null,
  template_key text not null references public.area_templates(key),
  starter_count integer not null check (starter_count >= 0),
  max_count integer not null check (max_count >= starter_count),
  primary key (house_type_key, house_type_version, template_key),
  foreign key (house_type_key, house_type_version)
    references public.house_types(key, version) on delete cascade
);
insert into public.house_type_rooms
  (house_type_key, house_type_version, template_key, starter_count, max_count)
select 'starter_cottage', 1, v.key, 1, v.maximum
from (values ('living_room', 1), ('kitchen', 1), ('bedroom', 3), ('bathroom', 2)) v(key, maximum)
where not exists (
  select 1 from public.house_type_rooms r where r.house_type_key='starter_cottage'
    and r.house_type_version=1 and r.template_key=v.key
);

alter table public.rooms add column if not exists house_type_key text default 'starter_cottage';
alter table public.rooms add column if not exists house_type_version integer default 1;
alter table public.rooms add column if not exists area_expansion_enabled boolean not null default false;
update public.rooms set house_type_key='starter_cottage', house_type_version=1
where house_type_key is null and house_type_version is null;
alter table public.rooms alter column house_type_key set not null;
alter table public.rooms alter column house_type_version set not null;
do $$ begin
  if not exists (select 1 from pg_constraint where conrelid='public.rooms'::regclass and conname='rooms_house_type_fk') then
    alter table public.rooms add constraint rooms_house_type_fk
      foreign key (house_type_key, house_type_version) references public.house_types(key, version);
  end if;
end $$;

create table if not exists public.areas (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  template_key text not null references public.area_templates(key),
  name text not null check (name=btrim(name) and char_length(name) between 1 and 40 and name !~ '[[:cntrl:]]'),
  starter_slot integer check (starter_slot > 0),
  created_at timestamptz not null default now(),
  unique (room_id, template_key, starter_slot),
  unique (room_id, id),
  unique (room_id, id, template_key)
);
create index if not exists areas_house_order_idx on public.areas(room_id, created_at, id);

create table if not exists public.area_purchases (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  area_id uuid not null unique,
  template_key text not null references public.area_templates(key),
  actor_id uuid not null,
  request_id uuid not null,
  request_payload jsonb not null,
  requested_name text not null,
  coins_paid integer not null check (coins_paid > 0),
  purchase_ordinal integer not null check (purchase_ordinal > 0),
  base_price integer not null check (base_price > 0),
  pricing_version integer not null check (pricing_version > 0),
  house_type_key text not null,
  house_type_version integer not null,
  created_at timestamptz not null default now(),
  unique (room_id, request_id),
  unique (room_id, template_key, purchase_ordinal),
  foreign key (room_id, area_id, template_key) references public.areas(room_id, id, template_key)
    deferrable initially deferred,
  foreign key (house_type_key, house_type_version) references public.house_types(key, version)
);

-- A published layout cannot change underneath an existing house. Taking the
-- parent lock also serializes rule edits against a house's first assignment.
create or replace function public.house_policy_guard() returns trigger
language plpgsql security definer set search_path = pg_catalog as $$
declare k text; v integer; published timestamptz;
begin
  if tg_table_name='house_types' then
    if tg_op='INSERT' then return new; end if;
    k:=old.key; v:=old.version;
    if tg_op='UPDATE' and old.published_at is null and new.published_at is not null
      and (new.key,new.version,new.name,new.max_total_rooms) is not distinct from
          (old.key,old.version,old.name,old.max_total_rooms) then return new; end if;
    published:=old.published_at;
  else
    if tg_op='INSERT' then k:=new.house_type_key; v:=new.house_type_version;
    else k:=old.house_type_key; v:=old.house_type_version; end if;
    select published_at into published from public.house_types where key=k and version=v for update;
    if tg_op='UPDATE' and (new.house_type_key, new.house_type_version) is distinct from (k,v) then
      raise exception 'house_policy_identity_immutable';
    end if;
  end if;
  if published is not null or exists (select 1 from public.rooms where house_type_key=k and house_type_version=v) then
    raise exception 'house_policy_in_use';
  end if;
  if tg_op='DELETE' then return old; end if;
  return new;
end $$;
create or replace trigger house_policy_guard before update or delete on public.house_types
for each row execute function public.house_policy_guard();
create or replace trigger house_type_rule_guard before insert or update or delete on public.house_type_rooms
for each row execute function public.house_policy_guard();

create or replace function public.house_type_validate() returns trigger
language plpgsql security definer set search_path = pg_catalog as $$
declare cap integer; starters bigint;
begin
  select max_total_rooms into cap from public.house_types
    where key=new.house_type_key and version=new.house_type_version for update;
  if not found then raise exception 'unknown_house_type'; end if;
  select coalesce(sum(starter_count),0) into starters from public.house_type_rooms
    where house_type_key=new.house_type_key and house_type_version=new.house_type_version;
  if starters > cap or not exists (
    select 1 from public.house_type_rooms where house_type_key=new.house_type_key
      and house_type_version=new.house_type_version and template_key='living_room' and starter_count>=1
  ) then raise exception 'invalid_house_starter_policy'; end if;
  update public.house_types set published_at=now() where key=new.house_type_key
    and version=new.house_type_version and published_at is null;
  return new;
end $$;
create or replace trigger house_type_validate before insert or update of house_type_key, house_type_version on public.rooms
for each row execute function public.house_type_validate();

create or replace function public.area_identity_and_capacity() returns trigger
language plpgsql security definer set search_path = pg_catalog as $$
declare h public.rooms; rule public.house_type_rooms; cap integer;
begin
  if tg_op='DELETE' then
    if exists (select 1 from public.rooms where id=old.room_id) then
      raise exception 'area_delete_not_supported';
    end if;
    return old;
  end if;
  new.name:=btrim(new.name);
  if tg_op='UPDATE' then
    if (new.id,new.room_id,new.template_key,new.starter_slot,new.created_at)
       is distinct from (old.id,old.room_id,old.template_key,old.starter_slot,old.created_at) then
      raise exception 'area_identity_immutable';
    end if;
    return new;
  end if;
  select * into h from public.rooms where id=new.room_id for update;
  if not found then raise exception 'unknown_house'; end if;
  select * into rule from public.house_type_rooms where house_type_key=h.house_type_key
    and house_type_version=h.house_type_version and template_key=new.template_key;
  if not found then raise exception 'area_template_not_allowed'; end if;
  select max_total_rooms into cap from public.house_types where key=h.house_type_key and version=h.house_type_version;
  if (select count(*) from public.areas where room_id=h.id)>=cap then raise exception 'house_full'; end if;
  if (select count(*) from public.areas where room_id=h.id and template_key=new.template_key)>=rule.max_count then
    raise exception 'area_template_limit';
  end if;
  if new.starter_slot is not null and new.starter_slot>rule.starter_count then
    raise exception 'invalid_starter_slot';
  end if;
  return new;
end $$;
create or replace trigger area_identity_and_capacity before insert or update or delete on public.areas
for each row execute function public.area_identity_and_capacity();

create or replace function public.provision_house_areas() returns trigger
language plpgsql security definer set search_path = pg_catalog as $$
begin
  insert into public.areas (room_id,template_key,name,starter_slot)
    select new.id,r.template_key,t.name,s.slot from public.house_type_rooms r
    join public.area_templates t on t.key=r.template_key
    cross join lateral generate_series(1,r.starter_count) s(slot)
    where r.house_type_key=new.house_type_key and r.house_type_version=new.house_type_version;
  return new;
end $$;
create or replace trigger provision_house_areas after insert on public.rooms
for each row execute function public.provision_house_areas();

-- Replay only fills missing starter slots, preserving custom names and paid rooms.
do $$ declare h public.rooms; begin
  for h in select * from public.rooms order by id for update loop
    update public.house_types set published_at=now() where key=h.house_type_key
      and version=h.house_type_version and published_at is null;
    insert into public.areas (room_id,template_key,name,starter_slot)
      select h.id,r.template_key,t.name,s.slot from public.house_type_rooms r
      join public.area_templates t on t.key=r.template_key
      cross join lateral generate_series(1,r.starter_count) s(slot)
      where r.house_type_key=h.house_type_key and r.house_type_version=h.house_type_version
        and not exists (select 1 from public.areas a where a.room_id=h.id
          and a.template_key=r.template_key and a.starter_slot=s.slot);
  end loop;
end $$;

alter table public.items add column if not exists area_id uuid;
update public.items i set area_id=a.id from public.areas a
where i.is_placed and i.area_id is null and a.room_id=i.room_id
  and a.template_key='living_room' and a.starter_slot=1;
create index if not exists items_area_idx on public.items(room_id,area_id);
do $$ begin
  if not exists (select 1 from pg_constraint where conrelid='public.items'::regclass and conname='items_area_house_fk') then
    alter table public.items add constraint items_area_house_fk foreign key (room_id,area_id)
      references public.areas(room_id,id) deferrable initially deferred;
  end if;
  if not exists (select 1 from pg_constraint where conrelid='public.items'::regclass and conname='items_area_placement_check') then
    alter table public.items add constraint items_area_placement_check check (is_placed=(area_id is not null));
  end if;
end $$;

-- Invoker context distinguishes legacy direct PATCH from the restricted v2 RPC.
-- No client-writable flag or header can impersonate a privileged RPC caller.
create or replace function public.item_client_contract_guard() returns trigger
language plpgsql security invoker set search_path = pg_catalog as $$
begin
  if current_user in ('authenticated','anon') and exists (
    select 1 from public.rooms where id=old.room_id and area_expansion_enabled
  ) then raise exception 'area_client_update_required'; end if;
  return new;
end $$;
create or replace trigger items_00_client_contract before update on public.items
for each row execute function public.item_client_contract_guard();

create or replace function public.normalize_item_area() returns trigger
language plpgsql security definer set search_path = pg_catalog as $$
declare default_area uuid;
begin
  if new.is_placed then
    if new.area_id is null then
      if tg_op='UPDATE' and old.is_placed then raise exception 'placed_item_requires_area'; end if;
      select id into default_area from public.areas where room_id=new.room_id
        and template_key='living_room' and starter_slot=1;
      if default_area is null then raise exception 'missing_starter_living_room'; end if;
      new.area_id:=default_area;
    end if;
    if not exists (select 1 from public.areas where id=new.area_id and room_id=new.room_id) then
      raise exception 'invalid_item_area';
    end if;
    if exists (select 1 from public.rooms where id=new.room_id and not area_expansion_enabled)
      and not exists (select 1 from public.areas where id=new.area_id and template_key='living_room' and starter_slot=1) then
      raise exception 'area_expansion_not_enabled';
    end if;
  else
    if new.area_id is not null then
      if tg_op='INSERT' then raise exception 'stored_item_has_area'; end if;
      if not old.is_placed or new.area_id is distinct from old.area_id then
        raise exception 'stored_item_has_area';
      end if;
    end if;
    new.area_id:=null;
  end if;
  return new;
end $$;
create or replace trigger items_10_area before insert or update on public.items
for each row execute function public.normalize_item_area();

-- Deferred checks permit atomic provisioning and area+receipt creation, while
-- forbidding missing starter slots or unreceipted paid rooms at commit.
create or replace function public.assert_house_area_integrity(p_room uuid) returns void
language plpgsql security definer set search_path = pg_catalog as $$
declare rid uuid:=p_room; h public.rooms; cap integer;
begin
  select * into h from public.rooms where id=rid;
  if not found then return; end if;
  select max_total_rooms into cap from public.house_types where key=h.house_type_key and version=h.house_type_version;
  if (select count(*) from public.areas where room_id=rid)>cap then raise exception 'house_full'; end if;
  if exists (
    select 1 from public.areas a left join public.house_type_rooms r
      on r.house_type_key=h.house_type_key and r.house_type_version=h.house_type_version and r.template_key=a.template_key
    where a.room_id=rid and (r.template_key is null or a.starter_slot>r.starter_count)
  ) or exists (
    select 1 from public.house_type_rooms r where r.house_type_key=h.house_type_key and r.house_type_version=h.house_type_version
      and (select count(*) from public.areas a where a.room_id=rid and a.template_key=r.template_key)>r.max_count
  ) then raise exception 'invalid_house_area_policy'; end if;
  if exists (
    select 1 from public.house_type_rooms r cross join lateral generate_series(1,r.starter_count) s(slot)
    where r.house_type_key=h.house_type_key and r.house_type_version=h.house_type_version
      and not exists (select 1 from public.areas a where a.room_id=rid and a.template_key=r.template_key and a.starter_slot=s.slot)
  ) then raise exception 'missing_starter_area'; end if;
  if exists (
    select 1 from public.areas a left join public.area_purchases p on p.area_id=a.id
    where a.room_id=rid and ((a.starter_slot is null and p.id is null) or (a.starter_slot is not null and p.id is not null))
  ) then raise exception 'invalid_area_receipt'; end if;
end $$;
create or replace function public.check_house_area_integrity() returns trigger
language plpgsql security definer set search_path = pg_catalog as $$
declare rid uuid;
begin
  if tg_table_name='rooms' then
    if tg_op='UPDATE' and (new.house_type_key,new.house_type_version) is not distinct from (old.house_type_key,old.house_type_version) then return null; end if;
    rid:=new.id;
  else
    if tg_op='DELETE' then rid:=old.room_id; else rid:=new.room_id; end if;
  end if;
  perform public.assert_house_area_integrity(rid);
  return null;
end $$;
drop trigger if exists house_area_integrity on public.rooms;
create constraint trigger house_area_integrity after insert or update on public.rooms
deferrable initially deferred for each row execute function public.check_house_area_integrity();
drop trigger if exists area_integrity on public.areas;
create constraint trigger area_integrity after insert or update or delete on public.areas
deferrable initially deferred for each row execute function public.check_house_area_integrity();
drop trigger if exists area_receipt_integrity on public.area_purchases;
create constraint trigger area_receipt_integrity after insert or update or delete on public.area_purchases
deferrable initially deferred for each row execute function public.check_house_area_integrity();

create or replace function public.area_receipt_immutable() returns trigger
language plpgsql security invoker set search_path = pg_catalog as $$
begin
  raise exception 'area_receipt_immutable';
end $$;
create or replace trigger area_receipt_immutable before update on public.area_purchases
for each row execute function public.area_receipt_immutable();

create or replace function public.area_template_pricing_version() returns trigger
language plpgsql security invoker set search_path = pg_catalog as $$
begin
  if new.key is distinct from old.key then raise exception 'area_template_identity_immutable'; end if;
  if (new.base_price,new.purchasable) is distinct from (old.base_price,old.purchasable) then
    new.pricing_version:=old.pricing_version+1;
  elsif new.pricing_version is distinct from old.pricing_version then raise exception 'pricing_version_managed'; end if;
  return new;
end $$;
create or replace trigger area_template_pricing_version before update on public.area_templates
for each row execute function public.area_template_pricing_version();

-- Paid ordinal 1,2,3,... -> base * 1,2,3,5,8,... . Bound the intermediate
-- values so even an enormous requested ordinal exits before integer overflow.
create or replace function public.area_price(p_base integer,p_ordinal integer) returns integer
language plpgsql immutable security invoker set search_path = pg_catalog as $$
declare a bigint:=p_base; b bigint:=p_base::bigint*2; n bigint; i integer;
begin
  if p_base is null or p_base<=0 or p_ordinal is null or p_ordinal<1 then raise exception 'invalid_area_price_input'; end if;
  for i in 2..p_ordinal loop
    n:=a+b; a:=b; b:=n;
    if a>2147483647 then raise exception 'area_price_overflow'; end if;
  end loop;
  return a::integer;
end $$;

-- Internal computation is shared by quote/purchase; callers own the house lock.
create or replace function public.area_quote_internal(p_room uuid,p_template text) returns jsonb
language plpgsql security definer set search_path = pg_catalog as $$
declare h public.rooms; t public.area_templates; r public.house_type_rooms;
  total bigint; owned bigint; ordinal bigint; cap integer; result jsonb; price integer;
begin
  select * into h from public.rooms where id=p_room;
  select * into t from public.area_templates where key=p_template;
  select * into r from public.house_type_rooms where house_type_key=h.house_type_key
    and house_type_version=h.house_type_version and template_key=p_template;
  select max_total_rooms into cap from public.house_types where key=h.house_type_key and version=h.house_type_version;
  select count(*),count(*) filter (where template_key=p_template) into total,owned from public.areas where room_id=p_room;
  result:=jsonb_build_object('room_id',p_room,'template_key',p_template,
    'house_type_key',h.house_type_key,'house_type_version',h.house_type_version,
    'total_owned',total,'template_owned',owned,'max_total_rooms',cap,'max_template_rooms',r.max_count,
    'coins',h.coins,'pricing_version',t.pricing_version,'price',null,'purchase_ordinal',null,'affordable',false);
  if not h.area_expansion_enabled then return result||jsonb_build_object('status','area_expansion_not_enabled'); end if;
  if r.template_key is null or t.key is null or not t.purchasable then return result||jsonb_build_object('status','area_template_unavailable'); end if;
  if total>=cap then return result||jsonb_build_object('status','house_full'); end if;
  if owned>=r.max_count then return result||jsonb_build_object('status','area_template_limit'); end if;
  select coalesce(max(purchase_ordinal),0)::bigint+1 into ordinal from public.area_purchases where room_id=p_room and template_key=p_template;
  if ordinal>2147483647 then raise exception 'area_price_overflow'; end if;
  price:=public.area_price(t.base_price,ordinal::integer);
  return result||jsonb_build_object('status','available','price',price,'purchase_ordinal',ordinal,'affordable',h.coins>=price);
end $$;

create or replace function public.get_area_quote(p_room uuid,p_template text) returns jsonb
language plpgsql security definer set search_path = pg_catalog as $$
begin
  if auth.uid() is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  perform 1 from public.rooms where id=p_room for share;
  perform 1 from public.area_templates where key=p_template for share;
  return public.area_quote_internal(p_room,p_template);
end $$;

create or replace function public.buy_area(
  p_room uuid,p_template text,p_name text,p_request_id uuid,p_expected_price integer,
  p_expected_ordinal integer,p_pricing_version integer,p_house_type_key text,p_house_type_version integer
) returns public.area_purchases
language plpgsql security definer set search_path = pg_catalog as $$
declare intent jsonb; receipt public.area_purchases; quote jsonb; area uuid; label text:=btrim(p_name); base integer;
begin
  if auth.uid() is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  if p_request_id is null or label is null or char_length(label) not between 1 and 40 or label ~ '[[:cntrl:]]' then raise exception 'invalid_area_purchase'; end if;
  intent:=jsonb_build_object('template_key',p_template,'name',label,'price',p_expected_price,
    'ordinal',p_expected_ordinal,'pricing_version',p_pricing_version,
    'house_type_key',p_house_type_key,'house_type_version',p_house_type_version);
  perform 1 from public.rooms where id=p_room for update;
  select * into receipt from public.area_purchases where room_id=p_room and request_id=p_request_id;
  if found then
    if receipt.actor_id is distinct from auth.uid() or receipt.request_payload is distinct from intent then raise exception 'area_request_conflict'; end if;
    return receipt;
  end if;
  select base_price into base from public.area_templates where key=p_template for share;
  quote:=public.area_quote_internal(p_room,p_template);
  if quote->>'status'<>'available' then raise exception '%',quote->>'status'; end if;
  if (quote->>'price')::integer is distinct from p_expected_price
    or (quote->>'purchase_ordinal')::integer is distinct from p_expected_ordinal
    or (quote->>'pricing_version')::integer is distinct from p_pricing_version
    or quote->>'house_type_key' is distinct from p_house_type_key
    or (quote->>'house_type_version')::integer is distinct from p_house_type_version then
    raise exception 'area_quote_changed';
  end if;
  update public.rooms set coins=coins-p_expected_price where id=p_room and coins>=p_expected_price;
  if not found then raise exception 'not enough coins'; end if;
  insert into public.areas (room_id,template_key,name) values (p_room,p_template,label) returning id into area;
  insert into public.area_purchases (room_id,area_id,template_key,actor_id,request_id,request_payload,
    requested_name,coins_paid,purchase_ordinal,base_price,pricing_version,house_type_key,house_type_version)
    values (p_room,area,p_template,auth.uid(),p_request_id,intent,label,p_expected_price,
      p_expected_ordinal,base,p_pricing_version,p_house_type_key,p_house_type_version) returning * into receipt;
  return receipt;
end $$;

create or replace function public.set_item_placement(
  p_room uuid,p_item uuid,p_area uuid,p_is_placed boolean,p_tile_x smallint,p_tile_y smallint,p_flipped boolean
) returns public.items
language plpgsql security definer set search_path = pg_catalog as $$
declare result public.items;
begin
  if auth.uid() is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  if p_is_placed is null or p_flipped is null or p_is_placed is distinct from (p_area is not null) then raise exception 'invalid_item_area'; end if;
  perform 1 from public.rooms where id=p_room for update;
  update public.items set is_placed=p_is_placed,area_id=p_area,tile_x=p_tile_x,tile_y=p_tile_y,flipped=p_flipped
    where id=p_item and room_id=p_room returning * into result;
  if not found then raise exception 'item_not_found'; end if;
  return result;
end $$;

-- Default Supabase privileges are deliberately reset on every replay. RLS and
-- column grants both matter; a member cannot mint rooms or edit policy/receipts.
alter table public.area_templates enable row level security;
alter table public.house_types enable row level security;
alter table public.house_type_rooms enable row level security;
alter table public.areas enable row level security;
alter table public.area_purchases enable row level security;
revoke all on public.area_templates,public.house_types,public.house_type_rooms,public.areas,public.area_purchases from public,anon,authenticated;
grant select on public.area_templates,public.house_types,public.house_type_rooms,public.areas,public.area_purchases to authenticated;
grant update (name) on public.areas to authenticated;
grant update (area_id) on public.items to authenticated;
drop policy if exists "read area templates" on public.area_templates;
create policy "read area templates" on public.area_templates for select to authenticated using (true);
drop policy if exists "read house types" on public.house_types;
create policy "read house types" on public.house_types for select to authenticated using (true);
drop policy if exists "read house rules" on public.house_type_rooms;
create policy "read house rules" on public.house_type_rooms for select to authenticated using (true);
drop policy if exists "members read areas" on public.areas;
create policy "members read areas" on public.areas for select to authenticated using (public.is_room_member(room_id));
drop policy if exists "members rename areas" on public.areas;
create policy "members rename areas" on public.areas for update to authenticated
  using (public.is_room_member(room_id)) with check (public.is_room_member(room_id));
drop policy if exists "members read area receipts" on public.area_purchases;
create policy "members read area receipts" on public.area_purchases for select to authenticated using (public.is_room_member(room_id));

revoke all on function public.house_policy_guard(),public.house_type_validate(),public.area_identity_and_capacity(),
  public.provision_house_areas(),public.item_client_contract_guard(),public.normalize_item_area(),
  public.assert_house_area_integrity(uuid),public.check_house_area_integrity(),public.area_receipt_immutable(),public.area_template_pricing_version(),
  public.area_price(integer,integer),public.area_quote_internal(uuid,text) from public,anon,authenticated;
revoke all on function public.get_area_quote(uuid,text),
  public.buy_area(uuid,text,text,uuid,integer,integer,integer,text,integer),
  public.set_item_placement(uuid,uuid,uuid,boolean,smallint,smallint,boolean) from public,anon,authenticated;
grant execute on function public.get_area_quote(uuid,text),
  public.buy_area(uuid,text,text,uuid,integer,integer,integer,text,integer),
  public.set_item_placement(uuid,uuid,uuid,boolean,smallint,smallint,boolean) to authenticated;

do $$ declare rid uuid; begin
  if not exists (select 1 from pg_publication_tables where pubname='supabase_realtime' and schemaname='public' and tablename='areas') then
    alter publication supabase_realtime add table public.areas;
  end if;
  -- Check existing houses too: deferred row triggers alone cannot detect old
  -- schema drift on a replay that inserts nothing.
  for rid in select id from public.rooms loop
    perform public.assert_house_area_integrity(rid);
  end loop;
end $$;
notify pgrst,'reload schema';
