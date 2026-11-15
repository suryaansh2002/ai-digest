-- Cosy-time coins (issue #23): capped per person per local day, spaced, members with a partner only, server-side.
\set ON_ERROR_STOP on
insert into auth.users (id, email) values
  ('23000000-0000-0000-0000-000000000001', 'tm1@x'),
  ('23000000-0000-0000-0000-000000000002', 'tm2@x'),
  ('23000000-0000-0000-0000-000000000003', 'tmstranger@x'),
  ('23000000-0000-0000-0000-000000000004', 'tmsolo@x');
insert into rooms (id, name, invite_code, timezone, coins, created_by) values
  ('23000000-0000-0000-0000-0000000000a1', 'TM', 'TMTMTM', 'UTC', 500, '23000000-0000-0000-0000-000000000001'),
  ('23000000-0000-0000-0000-0000000000a2', 'Solo', 'TMSOLO', 'UTC', 500, '23000000-0000-0000-0000-000000000004');
insert into room_members values
  ('23000000-0000-0000-0000-0000000000a1', '23000000-0000-0000-0000-000000000001'),
  ('23000000-0000-0000-0000-0000000000a1', '23000000-0000-0000-0000-000000000002'),
  ('23000000-0000-0000-0000-0000000000a2', '23000000-0000-0000-0000-000000000004');

set role authenticated;
select set_config('request.jwt.claim.sub', '23000000-0000-0000-0000-000000000001', false);

-- The first claim pays 2 into the shared wallet and says what is left.
create temp table first_claim as select public.claim_cosy_time('23000000-0000-0000-0000-0000000000a1') as r;
grant all on first_claim to authenticated;
do $$ begin
  assert (select r->>'reason' from first_claim) = 'paid', 'first claim is paid';
  assert (select (r->>'paid')::int from first_claim) = 2, 'a claim pays 2 coins';
  assert (select (r->>'coins')::int from first_claim) = 502, 'the new wallet total comes back';
  assert (select (r->>'remaining')::int from first_claim) = 2, 'two claims remain today';
  assert (select coins from rooms where id = '23000000-0000-0000-0000-0000000000a1') = 502, 'the shared wallet grew by 2';
end $$;

-- Rapid repeated calls (same transaction, so no time passes): none of them pays.
do $$ declare out jsonb; begin
  for i in 1..10 loop
    out := public.claim_cosy_time('23000000-0000-0000-0000-0000000000a1');
    assert out->>'reason' = 'too_soon' and (out->>'paid')::int = 0, 'a claim inside 25 seconds is refused';
  end loop;
  assert (select coins from rooms where id = '23000000-0000-0000-0000-0000000000a1') = 502, 'rapid claims paid nothing';
end $$;

-- Spaced claims pay until the cap, then stop; the cap holds however often it is asked.
reset role;
update cosy_claims set last_claimed_at = now() - interval '1 minute' where user_id = '23000000-0000-0000-0000-000000000001';
set role authenticated;
select set_config('request.jwt.claim.sub', '23000000-0000-0000-0000-000000000001', false);
do $$ declare out jsonb; begin
  out := public.claim_cosy_time('23000000-0000-0000-0000-0000000000a1');
  assert out->>'reason' = 'paid' and (out->>'remaining')::int = 1, 'second claim is paid';
end $$;
reset role;
update cosy_claims set last_claimed_at = now() - interval '1 minute' where user_id = '23000000-0000-0000-0000-000000000001';
set role authenticated;
select set_config('request.jwt.claim.sub', '23000000-0000-0000-0000-000000000001', false);
do $$ declare out jsonb; begin
  out := public.claim_cosy_time('23000000-0000-0000-0000-0000000000a1');
  assert out->>'reason' = 'paid' and (out->>'remaining')::int = 0, 'third claim is paid and is the last';
end $$;
reset role;
update cosy_claims set last_claimed_at = now() - interval '1 hour' where user_id = '23000000-0000-0000-0000-000000000001';
set role authenticated;
select set_config('request.jwt.claim.sub', '23000000-0000-0000-0000-000000000001', false);
do $$ declare out jsonb; begin
  for i in 1..5 loop
    out := public.claim_cosy_time('23000000-0000-0000-0000-0000000000a1');
    assert out->>'reason' = 'daily_cap' and (out->>'paid')::int = 0, 'past the cap nothing is paid';
  end loop;
  assert (select coins from rooms where id = '23000000-0000-0000-0000-0000000000a1') = 506, 'three claims paid 6 in total';
end $$;

-- The other person has their own allowance.
select set_config('request.jwt.claim.sub', '23000000-0000-0000-0000-000000000002', false);
do $$ declare out jsonb; begin
  out := public.claim_cosy_time('23000000-0000-0000-0000-0000000000a1');
  assert out->>'reason' = 'paid' and (out->>'remaining')::int = 2, 'the partner has their own three claims';
  assert (select coins from rooms where id = '23000000-0000-0000-0000-0000000000a1') = 508, 'and pays into the same wallet';
end $$;

-- A new local day starts a new allowance.
reset role;
update cosy_claims set day = day - 1 where user_id = '23000000-0000-0000-0000-000000000001';
set role authenticated;
select set_config('request.jwt.claim.sub', '23000000-0000-0000-0000-000000000001', false);
do $$ declare out jsonb; begin
  out := public.claim_cosy_time('23000000-0000-0000-0000-0000000000a1');
  assert out->>'reason' = 'paid' and (out->>'remaining')::int = 2, 'tomorrow brings a fresh allowance';
end $$;

-- A house with one member has nobody to be together with.
select set_config('request.jwt.claim.sub', '23000000-0000-0000-0000-000000000004', false);
do $$ declare out jsonb; begin
  out := public.claim_cosy_time('23000000-0000-0000-0000-0000000000a2');
  assert out->>'reason' = 'no_partner' and (out->>'paid')::int = 0, 'a solo house earns nothing';
  assert (select coins from rooms where id = '23000000-0000-0000-0000-0000000000a2') = 500, 'its wallet is untouched';
end $$;

-- A stranger and a signed-out caller are refused.
select set_config('request.jwt.claim.sub', '23000000-0000-0000-0000-000000000003', false);
do $$ begin
  begin perform public.claim_cosy_time('23000000-0000-0000-0000-0000000000a1'); raise exception 'stranger claimed';
  exception when others then if sqlerrm <> 'not a member' then raise; end if; end;
end $$;
select set_config('request.jwt.claim.sub', '', false);
do $$ begin
  begin perform public.claim_cosy_time('23000000-0000-0000-0000-0000000000a1'); raise exception 'signed out claimed';
  exception when others then if sqlerrm <> 'not a member' then raise; end if; end;
end $$;

-- Nobody can read or write the claims directly, or the cooldown column.
select set_config('request.jwt.claim.sub', '23000000-0000-0000-0000-000000000001', false);
do $$ begin
  begin perform 1 from cosy_claims; raise exception 'member read cosy_claims';
  exception when insufficient_privilege then null; end;
  begin update cosy_claims set claims = 0; raise exception 'member rewrote cosy_claims';
  exception when insufficient_privilege then null; end;
  begin insert into cosy_claims (user_id, room_id, day) values (auth.uid(), '23000000-0000-0000-0000-0000000000a1', current_date);
    raise exception 'member inserted into cosy_claims';
  exception when insufficient_privilege then null; end;
end $$;

-- The goodnight cooldown is server-only: a member's own attempt to clear it changes nothing.
reset role;
update room_members set last_goodnight_notified_at = now()
  where user_id = '23000000-0000-0000-0000-000000000001';
set role authenticated;
select set_config('request.jwt.claim.sub', '23000000-0000-0000-0000-000000000001', false);
do $$ declare changed integer; begin
  begin
    update room_members set last_goodnight_notified_at = null where user_id = auth.uid();
    get diagnostics changed = row_count;
    assert changed = 0, 'a member reset their own goodnight cooldown';
  exception when insufficient_privilege then null; end;
end $$;
reset role;
do $$ begin
  assert (select last_goodnight_notified_at is not null from room_members
          where user_id = '23000000-0000-0000-0000-000000000001'),
    'the goodnight cooldown survived the member''s attempt to clear it';
end $$;
