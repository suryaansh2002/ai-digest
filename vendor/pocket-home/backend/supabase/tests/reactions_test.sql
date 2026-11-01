-- Reactions: you can react to your partner's post, never to your own, and strangers can't react at all.
\set ON_ERROR_STOP on
insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-000000000091', 'r1@x'), ('00000000-0000-0000-0000-000000000092', 'r2@x'), ('00000000-0000-0000-0000-000000000093', 'r3@x');
insert into rooms (id, name, invite_code, timezone, created_by)
  values ('00000000-0000-0000-0000-0000000000a9', 'R', 'RRRRRR', 'UTC', '00000000-0000-0000-0000-000000000091');
insert into room_members values
  ('00000000-0000-0000-0000-0000000000a9', '00000000-0000-0000-0000-000000000091'),
  ('00000000-0000-0000-0000-0000000000a9', '00000000-0000-0000-0000-000000000092');
insert into quest_posts (id, room_id, user_id, quest_date, photo_path)
  values ('00000000-0000-0000-0000-0000000000b9', '00000000-0000-0000-0000-0000000000a9', '00000000-0000-0000-0000-000000000091', (now() at time zone 'UTC')::date, 'x');
do $$ begin assert (select prompt_key from quest_posts where id = '00000000-0000-0000-0000-0000000000b9') = 'free', 'new posts default to the free prompt key'; end $$;

insert into quest_posts (id, room_id, user_id, quest_date, photo_path)
  values ('00000000-0000-0000-0000-0000000000b8', '00000000-0000-0000-0000-0000000000a9', '00000000-0000-0000-0000-000000000092', (now() at time zone 'UTC')::date, 'y');

create function pg_temp.as_r(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000' || u, false); end $$;

set role authenticated;
-- the author cannot react to their own post
select pg_temp.as_r('91');
do $$ begin
  begin insert into reactions (post_id, user_id, emoji) values ('00000000-0000-0000-0000-0000000000b9', auth.uid(), '❤️');
    raise exception 'author reacted to own post';
  exception when insufficient_privilege or check_violation then null; end;
end $$;
-- a stranger cannot react
select pg_temp.as_r('93');
do $$ begin
  begin insert into reactions (post_id, user_id, emoji) values ('00000000-0000-0000-0000-0000000000b9', auth.uid(), '❤️');
    raise exception 'stranger reacted';
  exception when insufficient_privilege or check_violation then null; end;
end $$;
-- the partner can, and the author can see it
select pg_temp.as_r('92');
insert into reactions (post_id, user_id, emoji) values ('00000000-0000-0000-0000-0000000000b9', auth.uid(), '🔥');
-- ...and cannot re-point that reaction at their own post (the UPDATE policy must enforce the same rule)
do $$ begin
  begin update reactions set post_id = '00000000-0000-0000-0000-0000000000b8' where user_id = auth.uid();
    raise exception 'reaction moved to own post';
  exception when insufficient_privilege or check_violation then null; end;
end $$;
do $$ begin assert (select post_id from reactions where user_id = auth.uid()) = '00000000-0000-0000-0000-0000000000b9', 'reaction stays on the partner post'; end $$;
select pg_temp.as_r('91');
do $$ begin assert (select count(*) from reactions where post_id = '00000000-0000-0000-0000-0000000000b9') = 1, 'author should see the partner reaction'; end $$;
reset role;
\echo REACTION CHECKS PASSED
