-- Up to 5 photos per person per day. Only a person's FIRST post of the day earns coins and counts
-- toward the streak, so extra photos can't be farmed for coins.
alter table public.quest_posts drop constraint quest_posts_room_id_user_id_quest_date_key;
create index quest_posts_day_idx on public.quest_posts(room_id, quest_date, user_id);

create or replace function public.quest_post_before() returns trigger
language plpgsql security definer set search_path = public as $$
declare tz text;
begin
  select timezone into tz from rooms where id = new.room_id;
  if new.quest_date <> (now() at time zone tz)::date then
    raise exception 'quest_date must be today in the room timezone';
  end if;
  -- serialise a person's posts for the day so two quick taps can't slip past the cap
  perform pg_advisory_xact_lock(hashtextextended(new.user_id::text || new.quest_date::text, 0));
  if (select count(*) from quest_posts
        where room_id = new.room_id and user_id = new.user_id and quest_date = new.quest_date) >= 5 then
    raise exception 'daily photo limit reached';
  end if;
  return new;
end $$;

create or replace function public.quest_post_after() returns trigger
language plpgsql security definer set search_path = public as $$
declare r public.rooms; done int; new_streak int; bonus int := 10;
begin
  -- extra photos earn nothing
  if (select count(*) from quest_posts
        where room_id = new.room_id and user_id = new.user_id and quest_date = new.quest_date) > 1 then
    return new;
  end if;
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
