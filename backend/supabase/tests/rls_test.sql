-- Run after stubs + migrations on a scratch Postgres. Fails loudly on any violation.
\set ON_ERROR_STOP on
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-00000000000a', 'a@x', '{"display_name":"A"}'),
  ('00000000-0000-0000-0000-00000000000b', 'b@x', '{"display_name":"B"}'),
  ('00000000-0000-0000-0000-00000000000c', 'c@x', '{"display_name":"C"}');
grant select on all tables in schema storage to authenticated;
grant insert on storage.objects to authenticated;

create function pg_temp.as_user(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-00000000000' || u, false); end $$;

set role authenticated;
select pg_temp.as_user('a');
create temp table room_a as select * from public.create_room('Nook', 'Asia/Singapore');
grant all on room_a to authenticated;
do $$ begin assert (select count(*) from items) = 4, 'starter items missing'; assert (select coins from rooms) = 200, 'new rooms start with 200 coins'; end $$;

-- B joins with the code
select pg_temp.as_user('b');
select * from public.join_room((select invite_code from room_a));
-- C cannot join (full)
select pg_temp.as_user('c');
do $$ begin
  begin perform public.join_room((select invite_code from room_a)); raise exception 'C joined a full room';
  exception when others then if sqlerrm <> 'room is full' then raise; end if; end;
end $$;
-- C sees nothing and can change nothing
do $$ declare n int; begin
  assert (select count(*) from rooms) = 0, 'C sees rooms';
  assert (select count(*) from items) = 0, 'C sees items';
  assert (select count(*) from room_members) = 0, 'C sees members';
  assert (select count(*) from profiles) = 1, 'C sees other profiles';
  begin update rooms set coins = 9999; raise exception 'C edited coins'; exception when insufficient_privilege then null; end;
  update rooms set name = 'hacked'; get diagnostics n = row_count; assert n = 0, 'C renamed room';
  begin update items set tile_x = 0; raise exception 'direct item update allowed';
  exception when insufficient_privilege then null; end;
end $$;
do $$ begin
  begin perform public.buy_item((select id from room_a), 'food_berries'); raise exception 'C bought';
  exception when others then if sqlerrm <> 'not a member' then raise; end if; end;
  begin insert into storage.objects(bucket_id,name) values ('quest-photos', (select id::text from room_a)||'/x/y.jpg');
    raise exception 'C uploaded';
  exception when insufficient_privilege or others then if sqlerrm not like '%row-level security%' then raise; end if; end;
end $$;

-- Members cannot edit coins/invite_code directly, and buying costs coins
select pg_temp.as_user('a');
do $$ begin
  begin update rooms set coins = 9999; raise exception 'coin edit allowed';
  exception when insufficient_privilege then null; end;
  begin update rooms set invite_code = 'HACKED'; raise exception 'code edit allowed';
  exception when insufficient_privilege then null; end;
  perform public.buy_item((select id from room_a), 'food_berries');
  assert (select coins from rooms) = 195, 'coins not deducted';
  begin perform public.buy_egg((select id from room_a)); perform public.buy_egg((select id from room_a)); perform public.buy_egg((select id from room_a)); perform public.buy_egg((select id from room_a));
    raise exception 'bought with no coins';
  exception when others then if sqlerrm <> 'not enough coins' then raise; end if; end;
  assert (select count(*) from profiles) = 2, 'A should see self and B';
end $$;

-- Quest rewards
do $$ declare rid uuid := (select id from room_a); tz date := (now() at time zone 'Asia/Singapore')::date; begin
  insert into quest_posts(room_id,user_id,quest_date,prompt_key,photo_path) values (rid, auth.uid(), tz, 'p1', 'x');
  assert (select coins from rooms) = 205, 'first post should give +10 (195+10)';
  -- a second photo the same day is allowed but earns nothing
  insert into quest_posts(room_id,user_id,quest_date,prompt_key,photo_path) values (rid, auth.uid(), tz, 'p1', 'x');
  assert (select coins from rooms) = 205, 'extra photo must not earn coins';
  begin insert into quest_posts(room_id,user_id,quest_date,prompt_key,photo_path) values (rid, auth.uid(), tz-1, 'p1', 'x');
    raise exception 'back-dated post';
  exception when others then if sqlerrm not like 'quest_date must be today%' then raise; end if; end;
end $$;
select pg_temp.as_user('b');
insert into quest_posts(room_id,user_id,quest_date,prompt_key,photo_path)
  values ((select id from room_a), auth.uid(), (now() at time zone 'Asia/Singapore')::date, 'p1', 'y');
do $$ begin assert (select streak_count from rooms) = 1, 'streak not 1'; end $$;
\echo ALL RLS CHECKS PASSED
