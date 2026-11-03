-- Memory match (issue #17) as seeded by migration 0014: scored by moves, so the lower score wins.
\set ON_ERROR_STOP on
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-0000000000a9', 'ma@x', '{"display_name":"MA"}'),
  ('00000000-0000-0000-0000-0000000000b9', 'mb@x', '{"display_name":"MB"}');
insert into rooms (id, name, invite_code, timezone, coins, created_by)
  values ('00000000-0000-0000-0000-0000000000e9', 'M', 'MMMMMM', 'UTC', 100, '00000000-0000-0000-0000-0000000000a9');
insert into room_members (room_id, user_id) values
  ('00000000-0000-0000-0000-0000000000e9', '00000000-0000-0000-0000-0000000000a9'),
  ('00000000-0000-0000-0000-0000000000e9', '00000000-0000-0000-0000-0000000000b9');

do $$ declare g public.games; begin
  select * into g from games where key = 'memory_match';
  assert found, 'memory_match is not in the games table';
  assert g.kind = 'score' and g.higher_is_better = false and g.enabled, 'memory match is a score game where fewer moves win';
end $$;

create function pg_temp.as_u(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000' || u, false); end $$;
create temp table round_id (id uuid);
grant all on round_id to authenticated;

set role authenticated;
select pg_temp.as_u('a9');
insert into round_id select (public.start_game('00000000-0000-0000-0000-0000000000e9', 'memory_match')).id;
select public.submit_score((select id from round_id), 14, '{"moves":14,"seconds":61}');
select pg_temp.as_u('b9');
do $$ declare r jsonb; begin
  assert (public.start_game('00000000-0000-0000-0000-0000000000e9', 'memory_match')).id = (select id from round_id),
    'the partner plays the same round';
  r := public.submit_score((select id from round_id), 9, '{"moves":9,"seconds":48}');
  assert (r->>'finished')::boolean, 'both have played';
  assert (r->>'winner')::uuid = '00000000-0000-0000-0000-0000000000b9', 'nine moves beats fourteen';
end $$;
reset role;
do $$ begin
  assert (select coins from rooms where id = '00000000-0000-0000-0000-0000000000e9') = 110, 'five coins each';
  assert (select details->>'moves' from game_scores where score = 9) = '9', 'the details are kept';
end $$;
\echo MEMORY MATCH TESTS PASSED
