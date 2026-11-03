-- Memory match (issue #17): the first mini-game. Score = number of moves, so lower is better.
insert into public.games (key, name, kind, higher_is_better)
values ('memory_match', 'Memory match', 'score', false)
on conflict (key) do update set name = excluded.name, kind = excluded.kind, higher_is_better = excluded.higher_is_better;
