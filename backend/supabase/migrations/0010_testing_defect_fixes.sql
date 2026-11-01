-- Fixes for defects reproduced by the testing programme (docs/TESTING_DEFECTS.md).

-- REG-007: two partners posting their first photo at the same moment could deadlock (SQLSTATE 40P01).
-- Both inserts first took the shared FOR KEY SHARE lock on the rooms row (the foreign-key check), then
-- both asked quest_post_after for FOR UPDATE on that row and each waited for the other. Locking the
-- room row up front, in every post, makes concurrent posts queue here instead. The lock order is
-- always room row, then the per-person advisory lock, so this cannot introduce a new cycle.
create or replace function public.quest_post_before() returns trigger
language plpgsql security definer set search_path = public as $$
declare tz text;
begin
  select timezone into tz from rooms where id = new.room_id for update;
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

-- REG-006: 0007 stopped you reacting to your own post, but only on INSERT. The UPDATE policy let you
-- re-point an existing reaction at your own post, or at any post you could name in another house.
-- The new row must satisfy the same rule as an insert.
drop policy "change own reaction" on public.reactions;
create policy "change own reaction" on public.reactions for update to authenticated
  using (user_id = auth.uid())
  with check (user_id = auth.uid() and exists (
    select 1 from public.quest_posts p
    where p.id = post_id and public.is_room_member(p.room_id) and p.user_id <> auth.uid()));

-- REG-005: the app removes the uploaded photo and thumbnail when posting fails ("don't leave orphaned
-- files behind"), but Storage had no DELETE policy, so the removal silently did nothing. Owners may
-- delete their own uploads, but never a file a post still points at, so nobody can break a live post.
create policy "owners remove unposted photos" on storage.objects for delete to authenticated
  using (bucket_id = 'quest-photos'
         and public.is_room_member(((storage.foldername(name))[1])::uuid)
         and (storage.foldername(name))[2] = auth.uid()::text
         and not exists (select 1 from public.quest_posts p
                         where p.photo_path = objects.name or p.thumb_path = objects.name));
