-- Pocket Home: schema, RLS, RPCs, triggers, realtime, storage. See PROJECT_SPEC.md section 8.
-- Run once in the Supabase SQL editor.

-- ============ PROFILES ============
create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null default 'Me',
  character_key text not null default 'char_01',
  accent_color text not null default '#E8527A' check (accent_color ~ '^#[0-9A-Fa-f]{6}$'),
  created_at timestamptz not null default now()
);

create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, display_name)
  values (new.id, left(coalesce(nullif(trim(new.raw_user_meta_data->>'display_name'), ''), 'Me'), 40));
  return new;
end $$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- ============ ROOMS ============
create table public.rooms (
  id uuid primary key default gen_random_uuid(),
  name text not null default 'Our room',
  invite_code text not null unique,
  timezone text not null default 'UTC',
  wall_key text not null default 'wall_default',
  floor_key text not null default 'floor_default',
  coins integer not null default 100 check (coins >= 0),
  streak_count integer not null default 0,
  best_streak integer not null default 0,
  last_streak_date date,
  created_by uuid not null references auth.users(id),
  created_at timestamptz not null default now()
);

create table public.room_members (
  room_id uuid not null references public.rooms(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  joined_at timestamptz not null default now(),
  primary key (room_id, user_id)
);
create unique index room_members_one_room_per_user on public.room_members(user_id);

-- ============ CATALOG ============
-- starter_*: items given (already placed) to every new room. food_value: fullness restored.
create table public.catalog (
  key text primary key,
  kind text not null check (kind in ('furniture','decor','wall','floor','food','egg')),
  name text not null,
  price integer not null default 0 check (price >= 0),
  purchasable boolean not null default true,
  starter boolean not null default false,
  starter_x smallint,
  starter_y smallint,
  food_value smallint check (food_value is null or food_value between 1 and 100)
);

-- ============ ITEMS ============
create table public.items (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  item_key text not null references public.catalog(key),
  is_placed boolean not null default false,
  tile_x smallint,
  tile_y smallint,
  flipped boolean not null default false,
  created_at timestamptz not null default now()
);
create index items_room_idx on public.items(room_id);

-- ============ PETS ============
-- hatchable: false until the species' sprite exists (spec 8.5).
create table public.pet_species (
  key text primary key,
  display_name text not null,
  rarity text not null check (rarity in ('common','uncommon','rare')),
  weight integer not null check (weight > 0),
  hatchable boolean not null default false
);

create table public.pets (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  species_key text not null references public.pet_species(key),
  name text not null check (char_length(name) between 1 and 30),
  fullness smallint not null default 100 check (fullness between 0 and 100),
  last_fed_at timestamptz not null default now(),
  created_at timestamptz not null default now()
);
create index pets_room_idx on public.pets(room_id);

create table public.eggs (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  egg_key text not null default 'egg_basic',
  hatches_at timestamptz not null,
  hatched boolean not null default false,
  created_at timestamptz not null default now()
);
create index eggs_room_idx on public.eggs(room_id);

-- ============ QUESTS ============
create table public.quest_posts (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  user_id uuid not null references auth.users(id),
  quest_date date not null,
  prompt_key text not null,
  photo_path text not null,
  thumb_path text,
  caption text check (char_length(caption) <= 200),
  created_at timestamptz not null default now(),
  unique (room_id, user_id, quest_date)
);

create table public.reactions (
  post_id uuid not null references public.quest_posts(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  emoji text not null check (emoji in ('❤️','😂','😮','🥹','🔥')),
  primary key (post_id, user_id)
);

-- ============ HELPERS ============
create or replace function public.is_room_member(rid uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from room_members where room_id = rid and user_id = auth.uid());
$$;

create or replace function public.shares_room_with(uid uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (
    select 1 from room_members a join room_members b on a.room_id = b.room_id
    where a.user_id = auth.uid() and b.user_id = uid
  );
$$;

-- ============ RLS ============
alter table public.profiles     enable row level security;
alter table public.rooms        enable row level security;
alter table public.room_members enable row level security;
alter table public.catalog      enable row level security;
alter table public.items        enable row level security;
alter table public.pet_species  enable row level security;
alter table public.pets         enable row level security;
alter table public.eggs         enable row level security;
alter table public.quest_posts  enable row level security;
alter table public.reactions    enable row level security;

create policy "read self or roommate" on public.profiles for select to authenticated
  using (id = auth.uid() or public.shares_room_with(id));
create policy "update own profile" on public.profiles for update to authenticated
  using (id = auth.uid()) with check (id = auth.uid());
revoke update on public.profiles from authenticated;
grant update (display_name, character_key, accent_color) on public.profiles to authenticated;

-- coins and streaks only change via server functions/triggers
create policy "members read room" on public.rooms for select to authenticated
  using (public.is_room_member(id));
create policy "members update room" on public.rooms for update to authenticated
  using (public.is_room_member(id)) with check (public.is_room_member(id));
revoke update on public.rooms from authenticated;
grant update (name, wall_key, floor_key) on public.rooms to authenticated;

create policy "members read members" on public.room_members for select to authenticated
  using (public.is_room_member(room_id));

create policy "read catalog" on public.catalog for select to authenticated using (true);
create policy "read species" on public.pet_species for select to authenticated using (true);

create policy "members read items" on public.items for select to authenticated
  using (public.is_room_member(room_id));
create policy "members update items" on public.items for update to authenticated
  using (public.is_room_member(room_id)) with check (public.is_room_member(room_id));
revoke update on public.items from authenticated;
grant update (is_placed, tile_x, tile_y, flipped) on public.items to authenticated;

create policy "members read pets" on public.pets for select to authenticated
  using (public.is_room_member(room_id));
create policy "members update pets" on public.pets for update to authenticated
  using (public.is_room_member(room_id)) with check (public.is_room_member(room_id));
revoke update on public.pets from authenticated;
grant update (name) on public.pets to authenticated;
create policy "members read eggs" on public.eggs for select to authenticated
  using (public.is_room_member(room_id));

create policy "members read posts" on public.quest_posts for select to authenticated
  using (public.is_room_member(room_id));
create policy "post as self" on public.quest_posts for insert to authenticated
  with check (user_id = auth.uid() and public.is_room_member(room_id));

create policy "members read reactions" on public.reactions for select to authenticated
  using (exists (select 1 from public.quest_posts p
                 where p.id = post_id and public.is_room_member(p.room_id)));
create policy "react as self" on public.reactions for insert to authenticated
  with check (user_id = auth.uid() and exists (select 1 from public.quest_posts p
                 where p.id = post_id and public.is_room_member(p.room_id)));
create policy "change own reaction" on public.reactions for update to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "remove own reaction" on public.reactions for delete to authenticated
  using (user_id = auth.uid());

-- ============ RPCs ============
create or replace function public.create_room(p_name text, p_timezone text)
returns public.rooms language plpgsql security definer set search_path = public as $$
declare r public.rooms; code text;
begin
  if auth.uid() is null then raise exception 'not authenticated'; end if;
  if exists (select 1 from room_members where user_id = auth.uid()) then
    raise exception 'already in a room';
  end if;
  if not exists (select 1 from pg_timezone_names where name = p_timezone) then
    raise exception 'unknown timezone';
  end if;
  loop
    code := upper(substr(md5(random()::text || clock_timestamp()::text), 1, 6));
    exit when not exists (select 1 from rooms where invite_code = code);
  end loop;
  insert into rooms (name, timezone, invite_code, created_by)
    values (left(coalesce(nullif(trim(p_name), ''), 'Our room'), 40), p_timezone, code, auth.uid())
    returning * into r;
  insert into room_members (room_id, user_id) values (r.id, auth.uid());
  insert into items (room_id, item_key, is_placed, tile_x, tile_y)
    select r.id, c.key, true, c.starter_x, c.starter_y from catalog c where c.starter;
  return r;
end $$;

create or replace function public.join_room(p_code text)
returns public.rooms language plpgsql security definer set search_path = public as $$
declare r public.rooms;
begin
  if auth.uid() is null then raise exception 'not authenticated'; end if;
  -- lock the room row so two people can't both take the last seat
  select * into r from rooms where invite_code = upper(trim(p_code)) for update;
  if not found then raise exception 'invalid invite code'; end if;
  if exists (select 1 from room_members where user_id = auth.uid()) then
    raise exception 'already in a room';
  end if;
  if (select count(*) from room_members where room_id = r.id) >= 2 then
    raise exception 'room is full';
  end if;
  insert into room_members (room_id, user_id) values (r.id, auth.uid());
  return r;
end $$;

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
  insert into items (room_id, item_key) values (p_room, p_item_key) returning * into it;
  return it;
end $$;

create or replace function public.buy_egg(p_room uuid)
returns public.eggs language plpgsql security definer set search_path = public as $$
declare v_key text; v_price int; e public.eggs;
begin
  if not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  select c.key, c.price into v_key, v_price from catalog c
    where c.kind = 'egg' and c.purchasable order by c.price limit 1;
  if v_key is null then raise exception 'no egg available'; end if;
  update rooms set coins = coins - v_price where id = p_room and coins >= v_price;
  if not found then raise exception 'not enough coins'; end if;
  insert into eggs (room_id, egg_key, hatches_at)
    values (p_room, v_key, now() + interval '30 minutes') returning * into e;
  return e;
end $$;

create or replace function public.hatch_egg(p_egg uuid)
returns public.pets language plpgsql security definer set search_path = public as $$
declare e public.eggs; sp public.pet_species; pick numeric; total numeric; p public.pets;
begin
  select * into e from eggs where id = p_egg for update;
  if not found then raise exception 'egg not found'; end if;
  if not public.is_room_member(e.room_id) then raise exception 'not a member'; end if;
  if e.hatched then raise exception 'already hatched'; end if;
  if e.hatches_at > now() then raise exception 'egg is not ready yet'; end if;
  select sum(weight) into total from pet_species where hatchable;
  if total is null then raise exception 'no pets available to hatch yet'; end if;
  pick := random() * total;
  -- weighted random, entirely server-side
  select s.* into sp from (
    select ps.*, sum(ps.weight) over (order by ps.key) as running
    from pet_species ps where ps.hatchable
  ) s where s.running > pick order by s.running limit 1;
  insert into pets (room_id, species_key, name) values (e.room_id, sp.key, sp.display_name)
    returning * into p;
  update eggs set hatched = true where id = e.id;
  return p;
end $$;

create or replace function public.feed_pet(p_pet uuid, p_item uuid)
returns public.pets language plpgsql security definer set search_path = public as $$
declare pt public.pets; it public.items; v_food int; now_full int; p public.pets;
begin
  select * into pt from pets where id = p_pet for update;
  if not found then raise exception 'pet not found'; end if;
  if not public.is_room_member(pt.room_id) then raise exception 'not a member'; end if;
  select * into it from items where id = p_item and room_id = pt.room_id and not is_placed for update;
  if not found then raise exception 'food item not available'; end if;
  select c.food_value into v_food from catalog c where c.key = it.item_key and c.kind = 'food';
  if v_food is null then raise exception 'that item is not food'; end if;
  -- fullness decays about 4 points per hour (mirrors the client)
  now_full := greatest(0, pt.fullness - floor(extract(epoch from (now() - pt.last_fed_at)) / 3600 * 4)::int);
  delete from items where id = it.id;
  update pets set fullness = least(100, now_full + v_food), last_fed_at = now()
    where id = pt.id returning * into p;
  return p;
end $$;

-- Only signed-in users may call the RPCs.
revoke execute on function public.create_room(text, text) from public, anon;
revoke execute on function public.join_room(text) from public, anon;
revoke execute on function public.buy_item(uuid, text) from public, anon;
revoke execute on function public.buy_egg(uuid) from public, anon;
revoke execute on function public.hatch_egg(uuid) from public, anon;
revoke execute on function public.feed_pet(uuid, uuid) from public, anon;
grant execute on function public.create_room(text, text) to authenticated;
grant execute on function public.join_room(text) to authenticated;
grant execute on function public.buy_item(uuid, text) to authenticated;
grant execute on function public.buy_egg(uuid) to authenticated;
grant execute on function public.hatch_egg(uuid) to authenticated;
grant execute on function public.feed_pet(uuid, uuid) to authenticated;

-- ============ QUEST REWARDS (triggers, so clients can't cheat) ============
create or replace function public.quest_post_before() returns trigger
language plpgsql security definer set search_path = public as $$
declare tz text;
begin
  select timezone into tz from rooms where id = new.room_id;
  if new.quest_date <> (now() at time zone tz)::date then
    raise exception 'quest_date must be today in the room timezone';
  end if;
  return new;
end $$;
create trigger quest_post_before_ins before insert on public.quest_posts
  for each row execute function public.quest_post_before();

create or replace function public.quest_post_after() returns trigger
language plpgsql security definer set search_path = public as $$
declare r public.rooms; done int; new_streak int; bonus int := 10;
begin
  select * into r from rooms where id = new.room_id for update;
  select count(distinct user_id) into done from quest_posts
    where room_id = new.room_id and quest_date = new.quest_date;
  if done = 2 then
    new_streak := case when r.last_streak_date = new.quest_date - 1 then r.streak_count + 1 else 1 end;
    bonus := bonus + 20 + case when new_streak % 7 = 0 then 50 else 0 end;
    update rooms set coins = coins + bonus, streak_count = new_streak,
      best_streak = greatest(r.best_streak, new_streak), last_streak_date = new.quest_date
      where id = new.room_id;
  else
    update rooms set coins = coins + bonus where id = new.room_id;
  end if;
  return new;
end $$;
create trigger quest_post_after_ins after insert on public.quest_posts
  for each row execute function public.quest_post_after();

-- ============ REALTIME + STORAGE ============
alter publication supabase_realtime add table
  public.items, public.pets, public.eggs, public.quest_posts, public.reactions, public.rooms;

insert into storage.buckets (id, name, public)
  values ('quest-photos', 'quest-photos', false) on conflict (id) do nothing;

create policy "members read photos" on storage.objects for select to authenticated
  using (bucket_id = 'quest-photos'
         and public.is_room_member(((storage.foldername(name))[1])::uuid));

create policy "members upload own photos" on storage.objects for insert to authenticated
  with check (bucket_id = 'quest-photos'
         and public.is_room_member(((storage.foldername(name))[1])::uuid)
         and (storage.foldername(name))[2] = auth.uid()::text);
