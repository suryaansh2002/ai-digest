-- Photo feed variant (0015) and the notification log (0016).
\set ON_ERROR_STOP on
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-0000000000d6', 'pv1@x', '{"display_name":"PV1"}'),
  ('00000000-0000-0000-0000-0000000000d7', 'pv2@x', '{"display_name":"PV2"}');
insert into rooms (id, name, invite_code, timezone, coins, created_by)
  values ('00000000-0000-0000-0000-0000000000e6', 'PV', 'PVPVPV', 'UTC', 100, '00000000-0000-0000-0000-0000000000d6');
insert into room_members (room_id, user_id) values
  ('00000000-0000-0000-0000-0000000000e6', '00000000-0000-0000-0000-0000000000d6'),
  ('00000000-0000-0000-0000-0000000000e6', '00000000-0000-0000-0000-0000000000d7');
grant select, delete on storage.objects to authenticated;

-- A post with all three images, and an older-style post with no feed image: feed_path is optional.
insert into quest_posts (room_id, user_id, quest_date, prompt_key, photo_path, thumb_path, feed_path) values
  ('00000000-0000-0000-0000-0000000000e6', '00000000-0000-0000-0000-0000000000d6', (now() at time zone 'UTC')::date, 'q01',
   '00000000-0000-0000-0000-0000000000e6/00000000-0000-0000-0000-0000000000d6/posted.jpg',
   '00000000-0000-0000-0000-0000000000e6/00000000-0000-0000-0000-0000000000d6/posted-thumb.jpg',
   '00000000-0000-0000-0000-0000000000e6/00000000-0000-0000-0000-0000000000d6/posted-feed.jpg');
insert into quest_posts (room_id, user_id, quest_date, prompt_key, photo_path)
  values ('00000000-0000-0000-0000-0000000000e6', '00000000-0000-0000-0000-0000000000d7', (now() at time zone 'UTC')::date, 'q01',
          '00000000-0000-0000-0000-0000000000e6/00000000-0000-0000-0000-0000000000d7/old.jpg');
do $$ begin
  assert (select feed_path is null from quest_posts where photo_path like '%/old.jpg'), 'an older post has no feed image';
end $$;

insert into storage.objects (bucket_id, name)
select 'quest-photos', '00000000-0000-0000-0000-0000000000e6/00000000-0000-0000-0000-0000000000d6/' || f
from unnest(array['posted.jpg', 'posted-thumb.jpg', 'posted-feed.jpg', 'half-uploaded-feed.jpg']) f;

create function pg_temp.as_u(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000' || u, false); end $$;

set role authenticated;
select pg_temp.as_u('d6');
do $$ declare n int; begin
  -- The files of a posted photo cannot be removed, whichever size they are.
  delete from storage.objects where name like '%/posted%'; get diagnostics n = row_count;
  assert n = 0, 'a posted photo or one of its sizes was deleted';
  -- An upload that never became a post can be cleaned up by its owner.
  delete from storage.objects where name like '%/half-uploaded-feed.jpg'; get diagnostics n = row_count;
  assert n = 1, 'the owner could not remove an unposted upload';
end $$;

-- The partner cannot remove the other person's unposted files either.
reset role;
insert into storage.objects (bucket_id, name) values ('quest-photos', '00000000-0000-0000-0000-0000000000e6/00000000-0000-0000-0000-0000000000d6/orphan-feed.jpg');
set role authenticated;
select pg_temp.as_u('d7');
do $$ declare n int; begin
  delete from storage.objects where name like '%/orphan-feed.jpg'; get diagnostics n = row_count;
  assert n = 0, 'a different member deleted someone else''s upload';
end $$;

-- The notification log is invisible and unwritable to signed-in users.
do $$ begin
  begin perform count(*) from notification_log; raise exception 'read the log';
  exception when insufficient_privilege then null; end;
  begin insert into notification_log (kind, user_id, status) values ('t', auth.uid(), 'sent'); raise exception 'wrote the log';
  exception when insufficient_privilege then null; end;
end $$;
reset role;

-- The server (no end-user role) can write it, and the status is constrained.
insert into notification_log (kind, user_id, status, attempts) values ('quest-posted', '00000000-0000-0000-0000-0000000000d6', 'sent', 2);
do $$ begin
  assert (select count(*) from notification_log) = 1, 'the server could not write the log';
  begin insert into notification_log (kind, user_id, status) values ('t', '00000000-0000-0000-0000-0000000000d6', 'maybe'); raise exception 'accepted a bad status';
  exception when check_violation then null; end;
end $$;
\echo PHOTO VARIANT AND LOG TESTS PASSED
