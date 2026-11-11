-- Arrival notifications (0025): the cooldown column exists, and a signed-in member cannot write it.
\set ON_ERROR_STOP on
insert into auth.users (id, email) values
  ('5d000000-0000-0000-0000-000000000001', 'ar1@x'),
  ('5d000000-0000-0000-0000-000000000002', 'ar2@x');
insert into rooms (id, name, invite_code, timezone, coins, created_by)
  values ('5d000000-0000-0000-0000-0000000000a1', 'AR', 'ARARAR', 'UTC', 100, '5d000000-0000-0000-0000-000000000001');
insert into room_members (room_id, user_id) values
  ('5d000000-0000-0000-0000-0000000000a1', '5d000000-0000-0000-0000-000000000001'),
  ('5d000000-0000-0000-0000-0000000000a1', '5d000000-0000-0000-0000-000000000002');

do $$ begin
  assert (select count(*) from room_members where last_arrival_notified_at is null) >= 2, 'nobody has been announced yet';
end $$;

-- The server claims the cooldown with one conditional update: the second claim inside the window matches nothing.
do $$ declare first_claim integer; second_claim integer; begin
  update room_members set last_arrival_notified_at = now()
    where user_id = '5d000000-0000-0000-0000-000000000001'
      and (last_arrival_notified_at is null or last_arrival_notified_at < now() - interval '60 minutes');
  get diagnostics first_claim = row_count;
  update room_members set last_arrival_notified_at = now()
    where user_id = '5d000000-0000-0000-0000-000000000001'
      and (last_arrival_notified_at is null or last_arrival_notified_at < now() - interval '60 minutes');
  get diagnostics second_claim = row_count;
  assert first_claim = 1 and second_claim = 0, 'exactly one claim wins inside the cooldown';
end $$;

-- A signed-in member can read memberships but cannot change the cooldown (or anything else on them).
set role authenticated;
select set_config('request.jwt.claim.sub', '5d000000-0000-0000-0000-000000000001', false);
do $$ declare changed integer; begin
  perform count(*) from room_members;
  begin
    update room_members set last_arrival_notified_at = null where user_id = auth.uid();
    get diagnostics changed = row_count;
    assert changed = 0, 'a member reset their own arrival cooldown';
  exception when insufficient_privilege then null; end;
end $$;
reset role;
do $$ begin
  assert (select last_arrival_notified_at is not null from room_members where user_id = '5d000000-0000-0000-0000-000000000001'),
    'the cooldown survived the member''s attempt to clear it';
end $$;
