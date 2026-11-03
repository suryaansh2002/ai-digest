-- Notification bookkeeping columns (issue #12): only the server writes them, members can't touch them,
-- and strangers can't see them.
\set ON_ERROR_STOP on
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-0000000000f1', 'n1@x', '{"display_name":"N1"}'),
  ('00000000-0000-0000-0000-0000000000f2', 'n2@x', '{"display_name":"N2"}'),
  ('00000000-0000-0000-0000-0000000000f9', 'stranger@x', '{"display_name":"S"}');
insert into rooms (id, name, invite_code, timezone, coins, created_by)
  values ('00000000-0000-0000-0000-0000000000a1', 'N', 'NNNNNN', 'UTC', 0, '00000000-0000-0000-0000-0000000000f1');
insert into room_members (room_id, user_id) values
  ('00000000-0000-0000-0000-0000000000a1', '00000000-0000-0000-0000-0000000000f1'),
  ('00000000-0000-0000-0000-0000000000a1', '00000000-0000-0000-0000-0000000000f2');
insert into pets (id, room_id, species_key, name)
  values ('00000000-0000-0000-0000-0000000000b1', '00000000-0000-0000-0000-0000000000a1',
          (select key from pet_species limit 1), 'Mochi');

-- The server (no end-user role) sets both columns, and they start empty.
do $$ begin
  assert (select hungry_notified_at is null from pets where name = 'Mochi'), 'hungry_notified_at should start null';
  assert (select count(*) from room_members where last_fun_message is null and room_id = '00000000-0000-0000-0000-0000000000a1') = 2, 'last_fun_message should start null';
  update pets set hungry_notified_at = now() where name = 'Mochi';
  update room_members set last_fun_message = 'pet_misses'
    where user_id = '00000000-0000-0000-0000-0000000000f1';
  assert (select hungry_notified_at is not null from pets where name = 'Mochi'), 'server could not set hungry_notified_at';
  assert (select last_fun_message from room_members where user_id = '00000000-0000-0000-0000-0000000000f1') = 'pet_misses';
end $$;

set role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000f1', false);
do $$ declare n int; begin
  -- A member can read the pet but cannot change the column (column grants only allow name).
  assert (select hungry_notified_at is not null from pets where name = 'Mochi'), 'member should see the pet';
  begin update pets set hungry_notified_at = null; raise exception 'member cleared hungry_notified_at';
  exception when insufficient_privilege then null; end;
  -- room_members has no update policy: RLS matches no rows (or refuses outright).
  begin update room_members set last_fun_message = 'x'; get diagnostics n = row_count;
    assert n = 0, 'member edited last_fun_message';
  exception when insufficient_privilege then null; end;
  -- Renaming still works, and does not disturb the bookkeeping.
  update pets set name = 'Mochi 2' where id = '00000000-0000-0000-0000-0000000000b1';
  assert (select hungry_notified_at is not null from pets where name = 'Mochi 2'), 'rename cleared the flag';
end $$;

select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000f9', false);
do $$ begin
  assert (select count(*) from pets) = 0, 'stranger sees pets';
  assert (select count(*) from room_members where last_fun_message is not null and room_id = '00000000-0000-0000-0000-0000000000a1') = 0, 'stranger sees bookkeeping';
end $$;
reset role;

-- The server clears it again once the pet has recovered.
update pets set hungry_notified_at = null where name = 'Mochi 2';
do $$ begin assert (select hungry_notified_at is null from pets where name = 'Mochi 2'), 'server could not clear'; end $$;
\echo NOTIFICATION STATE TESTS PASSED
