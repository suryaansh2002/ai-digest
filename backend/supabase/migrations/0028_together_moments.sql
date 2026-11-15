-- Together moments (issue #23).
--
-- 1. Cosy-time coins. Staying on the same piece of furniture as your partner for about 30 seconds earns a small
--    reward: +2 coins into the shared wallet per claim, at most 3 claims per person per day (the day is the
--    house's own local day). The cap lives here, in a security-definer function, never in the client.
--    A claim is also refused if it comes less than 25 seconds after that person's previous one, so rapid
--    repeated calls cannot add up inside the daily allowance's first seconds, and if the house has only one
--    member (there is nobody to be together with).
--    Honest limit: poses live in presence, which is client-side, so the server cannot see that two people
--    were really seated together. A modified client could claim; the small amount and the cap keep that
--    nearly worthless (at most +6 per person per day).
-- 2. Goodnight notifications. Like arrival (0025), this column is the cooldown for "<name> went to bed": the
--    time of the last one sent for that person. Only the server (secret key) writes it; the existing row-level
--    security gives members read access to their house's memberships and no write access at all.
alter table public.room_members add column if not exists last_goodnight_notified_at timestamptz;

create table if not exists public.cosy_claims (
  user_id uuid not null references auth.users (id) on delete cascade,
  room_id uuid not null references public.rooms (id) on delete cascade,
  day date not null,
  claims integer not null default 0 check (claims >= 0),
  last_claimed_at timestamptz,
  primary key (user_id, day)
);
-- Row-level security with no policies, and no direct grants: the function below is the only way in or out.
alter table public.cosy_claims enable row level security;
revoke all on public.cosy_claims from public, anon, authenticated;

-- Claims one cosy-time reward for the caller. Always returns a result instead of raising for the ordinary
-- refusals, so the client can stop asking: {paid, reason, coins?, claimed_today, remaining}.
-- reason is one of: paid, no_partner, too_soon, daily_cap.
create or replace function public.claim_cosy_time(p_room uuid)
returns jsonb language plpgsql security definer set search_path = public as $$
declare
  c_amount constant integer := 2;
  c_cap constant integer := 3;
  c_gap constant interval := interval '25 seconds';
  v_user uuid := auth.uid();
  v_tz text;
  v_day date;
  v_row public.cosy_claims;
  v_coins integer;
begin
  if v_user is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  -- The wallet row is locked first, which also serialises two claims of the same person (or a claim and a
  -- purchase) so the cap and the spacing cannot be raced.
  select timezone into v_tz from rooms where id = p_room for update;
  if (select count(*) from room_members where room_id = p_room) < 2 then
    return jsonb_build_object('paid', 0, 'reason', 'no_partner', 'claimed_today', 0, 'remaining', 0);
  end if;
  v_day := (now() at time zone v_tz)::date;
  insert into cosy_claims (user_id, room_id, day) values (v_user, p_room, v_day)
    on conflict (user_id, day) do nothing;
  select * into v_row from cosy_claims where user_id = v_user and day = v_day for update;
  if v_row.claims >= c_cap then
    return jsonb_build_object('paid', 0, 'reason', 'daily_cap', 'claimed_today', v_row.claims, 'remaining', 0);
  end if;
  if v_row.last_claimed_at is not null and v_row.last_claimed_at > now() - c_gap then
    return jsonb_build_object('paid', 0, 'reason', 'too_soon', 'claimed_today', v_row.claims,
                              'remaining', c_cap - v_row.claims);
  end if;
  update cosy_claims set claims = claims + 1, last_claimed_at = now(), room_id = p_room
    where user_id = v_user and day = v_day;
  update rooms set coins = coins + c_amount where id = p_room returning coins into v_coins;
  return jsonb_build_object('paid', c_amount, 'reason', 'paid', 'coins', v_coins,
                            'claimed_today', v_row.claims + 1, 'remaining', c_cap - v_row.claims - 1);
end $$;

revoke execute on function public.claim_cosy_time(uuid) from public, anon;
grant execute on function public.claim_cosy_time(uuid) to authenticated;

notify pgrst, 'reload schema';
