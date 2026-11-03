-- House name limits (issue #36, migration 0017): trimmed, 1 to 40 characters, no control characters.
\set ON_ERROR_STOP on
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-0000000000c6', 'hn1@x', '{"display_name":"HN1"}'),
  ('00000000-0000-0000-0000-0000000000c8', 'hn2@x', '{"display_name":"HN2"}'),
  ('00000000-0000-0000-0000-0000000000c9', 'hn3@x', '{"display_name":"HN3"}');
insert into rooms (id, name, invite_code, timezone, coins, created_by)
  values ('00000000-0000-0000-0000-0000000000f6', 'Our Nook', 'HNHNHN', 'UTC', 100, '00000000-0000-0000-0000-0000000000c6');
insert into room_members (room_id, user_id) values
  ('00000000-0000-0000-0000-0000000000f6', '00000000-0000-0000-0000-0000000000c6'),
  ('00000000-0000-0000-0000-0000000000f6', '00000000-0000-0000-0000-0000000000c8');

create function pg_temp.as_u(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000' || u, false); end $$;

set role authenticated;
select pg_temp.as_u('c6');
do $$ declare n int; begin
  -- A member can rename the house, and the name is trimmed.
  update rooms set name = '   Sweet Home   ' where id = '00000000-0000-0000-0000-0000000000f6'; get diagnostics n = row_count;
  assert n = 1, 'a member could not rename the house';
  assert (select name from rooms where id = '00000000-0000-0000-0000-0000000000f6') = 'Sweet Home', 'the name was not trimmed';
  -- Names that are blank, too long or contain control characters are refused.
  begin update rooms set name = '    '; raise exception 'accepted a blank name';
  exception when check_violation then null; end;
  begin update rooms set name = ''; raise exception 'accepted an empty name';
  exception when check_violation then null; end;
  begin update rooms set name = repeat('x', 41); raise exception 'accepted a 41 character name';
  exception when check_violation then null; end;
  begin update rooms set name = E'bad\nname'; raise exception 'accepted a control character';
  exception when check_violation then null; end;
  -- Exactly 40 is fine, and emoji count as characters.
  update rooms set name = repeat('x', 40); assert (select char_length(name) from rooms) = 40;
  update rooms set name = 'Our place 🏡'; assert (select name from rooms) = 'Our place 🏡';
end $$;

-- Someone outside the house cannot rename it (the update matches no row).
select pg_temp.as_u('c9');
do $$ declare n int; begin
  update rooms set name = 'Hijacked' where id = '00000000-0000-0000-0000-0000000000f6'; get diagnostics n = row_count;
  assert n = 0, 'an outsider renamed the house';
end $$;
reset role;
do $$ begin assert (select name from rooms where id = '00000000-0000-0000-0000-0000000000f6') = 'Our place 🏡'; end $$;

-- Creating a house trims and limits its name too: a long name with a space at character 40 stays valid.
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000c9', false);
set role authenticated;
do $$ declare r public.rooms; begin
  r := public.create_room(repeat('a', 39) || ' ' || repeat('b', 20), 'UTC');
  assert r.name = repeat('a', 39), 'the created name should be cut to 40 and trimmed, got ' || r.name;
  assert char_length(r.name) <= 40;
end $$;
reset role;
\echo HOUSE NAME TESTS PASSED
