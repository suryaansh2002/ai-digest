-- Petting and playing with a pet (issue #11): members only, rate-limited, never touches hunger or coins.
\set ON_ERROR_STOP on
insert into auth.users (id, email) values
  ('5e000000-0000-0000-0000-000000000001', 'pi1@x'),
  ('5e000000-0000-0000-0000-000000000002', 'pi2@x'),
  ('5e000000-0000-0000-0000-000000000003', 'pistranger@x');
insert into rooms (id, name, invite_code, timezone, coins, created_by)
  values ('5e000000-0000-0000-0000-0000000000a1', 'PI', 'PIPIPI', 'UTC', 500, '5e000000-0000-0000-0000-000000000001');
insert into room_members values
  ('5e000000-0000-0000-0000-0000000000a1', '5e000000-0000-0000-0000-000000000001'),
  ('5e000000-0000-0000-0000-0000000000a1', '5e000000-0000-0000-0000-000000000002');
insert into pets (id, room_id, species_key, name, fullness, last_fed_at)
  values ('5e000000-0000-0000-0000-0000000000b1', '5e000000-0000-0000-0000-0000000000a1',
          (select key from pet_species limit 1), 'Biscuit', 40, now() - interval '1 hour');

do $$ begin
  assert (select last_petted_at is null from pets where name = 'Biscuit'), 'a pet starts un-petted';
end $$;

set role authenticated;
select set_config('request.jwt.claim.sub', '5e000000-0000-0000-0000-000000000001', false);

-- A member pets it: the time is recorded, hunger and the wallet are untouched.
create temp table petted1 as select * from public.pet_interact('5e000000-0000-0000-0000-0000000000b1');
grant all on petted1 to authenticated;
do $$ begin
  assert (select last_petted_at is not null from petted1), 'petting is recorded';
  assert (select fullness from petted1) = 40, 'petting does not feed';
  assert (select coins from rooms where id = '5e000000-0000-0000-0000-0000000000a1') = 500, 'petting is free and pays nothing';
end $$;

-- Straight away again (even the other member): rate-limited, the same time comes back.
select set_config('request.jwt.claim.sub', '5e000000-0000-0000-0000-000000000002', false);
do $$ declare again public.pets; begin
  again := public.pet_interact('5e000000-0000-0000-0000-0000000000b1');
  assert again.last_petted_at = (select last_petted_at from petted1), 'a second tap inside 10 seconds does not rewrite';
end $$;

-- A stranger cannot, and a missing pet is refused.
select set_config('request.jwt.claim.sub', '5e000000-0000-0000-0000-000000000003', false);
do $$ begin
  begin perform public.pet_interact('5e000000-0000-0000-0000-0000000000b1'); raise exception 'stranger petted';
  exception when others then if sqlerrm <> 'not a member' then raise; end if; end;
  begin perform public.pet_interact('5e000000-0000-0000-0000-00000000dead'); raise exception 'missing pet petted';
  exception when others then if sqlerrm <> 'pet not found' then raise; end if; end;
end $$;

-- Nobody can write the column directly.
select set_config('request.jwt.claim.sub', '5e000000-0000-0000-0000-000000000001', false);
do $$ begin
  begin update pets set last_petted_at = null; raise exception 'member wrote last_petted_at';
  exception when insufficient_privilege then null; end;
end $$;

-- After the window has passed, it moves forward.
reset role;
update pets set last_petted_at = now() - interval '1 minute' where name = 'Biscuit';
set role authenticated;
select set_config('request.jwt.claim.sub', '5e000000-0000-0000-0000-000000000002', false);
do $$ declare later public.pets; begin
  later := public.pet_interact('5e000000-0000-0000-0000-0000000000b1');
  assert later.last_petted_at > now() - interval '5 seconds', 'a later tap is recorded';
end $$;
reset role;

do $$ begin raise notice 'PET INTERACTION TESTS PASSED'; end $$;
