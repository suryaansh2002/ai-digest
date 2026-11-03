-- Mini-game framework (issue #8): asynchronous rounds, scores and a capped coin reward.
-- Clients can only read these tables; every change goes through the functions below.
--
-- A "round" is one game_sessions row. There is at most one active round per room and game. Each of the
-- two members plays it on their own time; a score-based round finishes when both have submitted. Turn-based
-- games keep their board in `state` and `turn_user`, and finish through their own function that calls
-- award_game_coins. Rounds that the partner never plays expire after 48 hours so they cannot block a game.

-- ============ TABLES ============
create table public.games (
  key text primary key check (key ~ '^[a-z0-9_]{1,40}$'),
  name text not null,
  kind text not null check (kind in ('score', 'turn')),
  higher_is_better boolean not null default true,
  enabled boolean not null default true
);

create table public.game_sessions (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references public.rooms(id) on delete cascade,
  game_key text not null references public.games(key),
  seed integer not null default (floor(random() * 2147483646) + 1)::integer,
  status text not null default 'active' check (status in ('active', 'finished', 'expired')),
  state jsonb not null default '{}'::jsonb,
  turn_user uuid references auth.users(id) on delete set null,
  winner uuid references auth.users(id) on delete set null, -- null on a finished round means a tie
  started_by uuid not null references auth.users(id) on delete cascade,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null default now() + interval '48 hours',
  finished_at timestamptz
);
create unique index game_sessions_one_active on public.game_sessions(room_id, game_key) where status = 'active';
create index game_sessions_room_idx on public.game_sessions(room_id, created_at desc);

create table public.game_scores (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references public.game_sessions(id) on delete cascade,
  room_id uuid not null references public.rooms(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  score integer not null check (score between 0 and 1000000),
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique (session_id, user_id)
);
create index game_scores_room_idx on public.game_scores(room_id);

-- Coins earned from games per person per room-local day: what the daily cap is checked against.
create table public.game_rewards (
  user_id uuid not null references auth.users(id) on delete cascade,
  reward_date date not null,
  room_id uuid not null references public.rooms(id) on delete cascade,
  coins integer not null default 0 check (coins >= 0),
  primary key (user_id, reward_date)
);

-- ============ ACCESS ============
alter table public.games enable row level security;
alter table public.game_sessions enable row level security;
alter table public.game_scores enable row level security;
alter table public.game_rewards enable row level security;

create policy "read games" on public.games for select to authenticated using (true);
create policy "members read game sessions" on public.game_sessions for select to authenticated
  using (public.is_room_member(room_id));
create policy "members read game scores" on public.game_scores for select to authenticated
  using (public.is_room_member(room_id));
create policy "read own game rewards" on public.game_rewards for select to authenticated
  using (user_id = auth.uid());

revoke all on public.games, public.game_sessions, public.game_scores, public.game_rewards from anon, authenticated;
grant select on public.games, public.game_sessions, public.game_scores, public.game_rewards to authenticated;

-- ============ COINS ============
-- Internal: not callable by clients. Pays the lesser of the per-game amount and what is left of the
-- person's daily cap, into the shared wallet. Keep the two numbers in step with MINIGAMES in
-- frontend/src/game/economy.ts (a test checks this).
create or replace function public.award_game_coins(p_room uuid, p_user uuid) returns integer
language plpgsql security definer set search_path = public as $$
declare
  v_per_game int := 5;
  v_daily_cap int := 20;
  v_tz text; v_today date; v_earned int; v_grant int;
begin
  -- Rooms first, like the quest rewards, so concurrent coin changes queue instead of deadlocking.
  select timezone into v_tz from rooms where id = p_room for update;
  v_today := (now() at time zone v_tz)::date;
  insert into game_rewards (user_id, reward_date, room_id) values (p_user, v_today, p_room)
    on conflict (user_id, reward_date) do nothing;
  select coins into v_earned from game_rewards where user_id = p_user and reward_date = v_today for update;
  v_grant := least(v_per_game, v_daily_cap - v_earned);
  if v_grant <= 0 then return 0; end if;
  update game_rewards set coins = coins + v_grant where user_id = p_user and reward_date = v_today;
  update rooms set coins = coins + v_grant where id = p_room;
  return v_grant;
end $$;
revoke all on function public.award_game_coins(uuid, uuid) from public, anon, authenticated;

-- ============ ROUNDS ============
-- Returns this game's active round for the room, creating a fresh one (with a server-chosen seed) when
-- there is none. Whether it is "yours to play" or "waiting for your partner" is read from the scores.
create or replace function public.start_game(p_room uuid, p_game text) returns public.game_sessions
language plpgsql security definer set search_path = public as $$
declare g public.games; s public.game_sessions;
begin
  if auth.uid() is null or not public.is_room_member(p_room) then raise exception 'not a member'; end if;
  select * into g from games where key = p_game and enabled;
  if not found then raise exception 'unknown game'; end if;
  perform 1 from rooms where id = p_room for update; -- serialises concurrent starts for this room
  update game_sessions set status = 'expired', finished_at = now()
    where room_id = p_room and game_key = p_game and status = 'active' and expires_at <= now();
  select * into s from game_sessions where room_id = p_room and game_key = p_game and status = 'active';
  if found then return s; end if;
  insert into game_sessions (room_id, game_key, started_by, turn_user)
    values (p_room, p_game, auth.uid(), case when g.kind = 'turn' then auth.uid() end)
    returning * into s;
  return s;
end $$;

-- Records the caller's score for a score-based round, pays the capped reward, and finishes the round when
-- both members have played. One score per person per round, so replaying cannot farm coins.
create or replace function public.submit_score(p_session uuid, p_score integer, p_details jsonb default '{}'::jsonb)
returns jsonb language plpgsql security definer set search_path = public as $$
declare
  v_room uuid; s public.game_sessions; g public.games;
  v_awarded int; v_count int; v_other record; v_mine int; v_winner uuid; v_finished boolean := false;
begin
  select room_id into v_room from game_sessions where id = p_session;
  if not found then raise exception 'round not found'; end if;
  if auth.uid() is null or not public.is_room_member(v_room) then raise exception 'not a member'; end if;
  perform 1 from rooms where id = v_room for update; -- rooms before sessions, as in start_game
  select * into s from game_sessions where id = p_session for update;
  select * into g from games where key = s.game_key;
  if g.kind <> 'score' then raise exception 'this game does not take scores'; end if;
  if s.status <> 'active' then raise exception 'this round is over'; end if;
  -- (start_game is what marks a stale round expired; raising here would undo an update anyway.)
  if s.expires_at <= now() then raise exception 'this round has expired'; end if;
  if exists (select 1 from game_scores where session_id = s.id and user_id = auth.uid()) then
    raise exception 'already played this round';
  end if;
  insert into game_scores (session_id, room_id, user_id, score, details)
    values (s.id, s.room_id, auth.uid(), p_score, coalesce(p_details, '{}'::jsonb));
  v_awarded := public.award_game_coins(s.room_id, auth.uid());
  select count(*) into v_count from game_scores where session_id = s.id;
  if v_count >= 2 then
    v_mine := p_score;
    select user_id, score into v_other from game_scores where session_id = s.id and user_id <> auth.uid();
    v_winner := case
      when v_mine = v_other.score then null
      when (v_mine > v_other.score) = g.higher_is_better then auth.uid()
      else v_other.user_id end;
    update game_sessions set status = 'finished', finished_at = now(), winner = v_winner where id = s.id;
    v_finished := true;
  end if;
  return jsonb_build_object(
    'awarded', v_awarded,
    'finished', v_finished,
    'winner', v_winner,
    'earned_today', (select coins from game_rewards
                      where user_id = auth.uid() and reward_date = (now() at time zone (select timezone from rooms where id = s.room_id))::date)
  );
end $$;

revoke execute on function public.start_game(uuid, text) from public, anon;
revoke execute on function public.submit_score(uuid, integer, jsonb) from public, anon;
grant execute on function public.start_game(uuid, text) to authenticated;
grant execute on function public.submit_score(uuid, integer, jsonb) to authenticated;

-- ============ REALTIME ============
-- The partner's screen updates when a round starts or finishes and when a score arrives.
alter publication supabase_realtime add table public.game_sessions, public.game_scores;
