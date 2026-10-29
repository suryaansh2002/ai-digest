-- Push subscriptions: people see and change only their own rows; nobody can set the reminder date.
\set ON_ERROR_STOP on
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-0000000000e1', 'd1@x', '{"display_name":"D1"}'),
  ('00000000-0000-0000-0000-0000000000e2', 'd2@x', '{"display_name":"D2"}');
create function pg_temp.as_u(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000' || u, false); end $$;

set role authenticated;
select pg_temp.as_u('e1');
insert into push_subscriptions (user_id, endpoint, p256dh, auth) values (auth.uid(), 'https://push.example/1', 'k', 'a');
do $$ begin
  begin insert into push_subscriptions (user_id, endpoint, p256dh, auth)
    values ('00000000-0000-0000-0000-0000000000e2', 'https://push.example/2', 'k', 'a');
    raise exception 'inserted a row for someone else';
  exception when insufficient_privilege or check_violation then null; end;
end $$;

select pg_temp.as_u('e2');
do $$ declare n int; begin
  assert (select count(*) from push_subscriptions) = 0, 'D2 sees D1 subscription';
  delete from push_subscriptions; get diagnostics n = row_count; assert n = 0, 'D2 deleted D1 subscription';
  update push_subscriptions set p256dh = 'x'; get diagnostics n = row_count; assert n = 0, 'D2 edited D1 subscription';
  begin update rooms set last_reminder_date = current_date; raise exception 'edited last_reminder_date';
  exception when insufficient_privilege then null; end;
end $$;

select pg_temp.as_u('e1');
do $$ declare n int; begin
  assert (select count(*) from push_subscriptions) = 1, 'D1 cannot see own subscription';
  delete from push_subscriptions; get diagnostics n = row_count; assert n = 1, 'D1 cannot delete own subscription';
end $$;
reset role;
\echo PUSH TESTS PASSED
