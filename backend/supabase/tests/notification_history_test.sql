-- Notification history (0022): readable by the sender and the recipient only, and by nobody to change.
\set ON_ERROR_STOP on
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-0000000000a5', 'nh1@x', '{"display_name":"NH1"}'),
  ('00000000-0000-0000-0000-0000000000a6', 'nh2@x', '{"display_name":"NH2"}'),
  ('00000000-0000-0000-0000-0000000000a8', 'nh3@x', '{"display_name":"NH3"}');
insert into notification_history (recipient_id, sender_id, kind, key, title, body, status) values
  ('00000000-0000-0000-0000-0000000000a6', '00000000-0000-0000-0000-0000000000a5', 'nudge', 'miss', 'Pocket Home', 'NH1 misses you.', 'sent'),
  ('00000000-0000-0000-0000-0000000000a5', null, 'daily-reminder', null, 'Today''s quest is waiting', 'Take a photo.', 'no_subscription');

create function pg_temp.as_u(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000' || u, false); end $$;

set role authenticated;
select pg_temp.as_u('a5');
do $$ begin
  assert (select count(*) from notification_history) = 2, 'a person sees what they sent and what they received';
end $$;
select pg_temp.as_u('a6');
do $$ begin
  assert (select count(*) from notification_history) = 1, 'the recipient sees only what was sent to them';
  assert (select body from notification_history) = 'NH1 misses you.', 'and its words';
  -- Nobody can write, change or remove history from the app.
  begin insert into notification_history (recipient_id, kind, title, body, status) values (auth.uid(), 'nudge', 't', 'b', 'sent'); raise exception 'wrote history';
  exception when insufficient_privilege then null; end;
  begin update notification_history set body = 'x'; raise exception 'changed history';
  exception when insufficient_privilege then null; end;
  begin delete from notification_history; raise exception 'deleted history';
  exception when insufficient_privilege then null; end;
end $$;
-- A stranger sees nothing.
select pg_temp.as_u('a8');
do $$ begin
  assert (select count(*) from notification_history) = 0, 'a stranger saw someone else''s history';
end $$;
reset role;
