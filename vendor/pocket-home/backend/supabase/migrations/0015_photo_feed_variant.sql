-- Photo quality (issue #38): a third image per post, sized for a phone feed.
-- thumb_path stays the small (400px) placeholder and photo_path the full photo. Posts made before this
-- migration have no feed image; the app falls back to their full photo.
alter table public.quest_posts add column if not exists feed_path text;

-- The delete policy for unposted photos must also protect the new file: without this a member could remove
-- a posted feed image, because it would no longer count as "unposted" only if it were referenced.
drop policy if exists "owners remove unposted photos" on storage.objects;
create policy "owners remove unposted photos" on storage.objects for delete to authenticated
  using (bucket_id = 'quest-photos'
         and public.is_room_member(((storage.foldername(name))[1])::uuid)
         and (storage.foldername(name))[2] = auth.uid()::text
         and not exists (select 1 from public.quest_posts p
                         where p.photo_path = objects.name
                            or p.thumb_path = objects.name
                            or p.feed_path = objects.name));
