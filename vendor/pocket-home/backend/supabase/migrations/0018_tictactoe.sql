-- Tic-tac-toe (issue #18): the second mini-game, and the first turn-based one. The board lives in
-- game_sessions.state and every rule is enforced here, so a client cannot move out of turn, take a taken
-- cell, or claim a win. The person who starts the round is X and moves first; the partner is O.

insert into public.games (key, name, kind, higher_is_better)
values ('tictactoe', 'Tic-tac-toe', 'turn', true)
on conflict (key) do update set name = excluded.name, kind = excluded.kind, higher_is_better = excluded.higher_is_better;

-- Plays one move. Returns the updated round. state is {"cells": [9 of "", "X" or "O"], "last": cell,
-- "last_by": user, "line": the winning three cells or null}. A finished round pays both players the flat
-- mini-game reward (through the daily cap), and the "your turn" push is fired by the existing turn_user trigger.
create or replace function public.ttt_move(p_session uuid, p_cell integer) returns public.game_sessions
language plpgsql security definer set search_path = public as $$
declare
  v_room uuid; s public.game_sessions; v_other uuid; v_mark text; v_cells jsonb;
  v_lines int[] := array[array[0,1,2], array[3,4,5], array[6,7,8], array[0,3,6], array[1,4,7], array[2,5,8], array[0,4,8], array[2,4,6]];
  v_line int[]; v_won int[]; v_full boolean;
begin
  select room_id into v_room from game_sessions where id = p_session;
  if not found then raise exception 'round not found'; end if;
  if auth.uid() is null or not public.is_room_member(v_room) then raise exception 'not a member'; end if;
  perform 1 from rooms where id = v_room for update; -- rooms before sessions, like the other game functions
  select * into s from game_sessions where id = p_session for update;
  if s.game_key <> 'tictactoe' then raise exception 'not a tic-tac-toe round'; end if;
  if s.status <> 'active' then raise exception 'this round is over'; end if;
  if s.expires_at <= now() then raise exception 'this round has expired'; end if;
  if s.turn_user is distinct from auth.uid() then raise exception 'not your turn'; end if;
  if p_cell is null or p_cell < 0 or p_cell > 8 then raise exception 'invalid cell'; end if;
  select user_id into v_other from room_members where room_id = s.room_id and user_id <> auth.uid() limit 1;
  if v_other is null then raise exception 'no partner yet'; end if;

  v_cells := coalesce(s.state -> 'cells', '["","","","","","","","",""]'::jsonb);
  if v_cells ->> p_cell <> '' then raise exception 'cell taken'; end if;
  v_mark := case when auth.uid() = s.started_by then 'X' else 'O' end;
  v_cells := jsonb_set(v_cells, array[p_cell::text], to_jsonb(v_mark));

  foreach v_line slice 1 in array v_lines loop
    if v_cells ->> v_line[1] = v_mark and v_cells ->> v_line[2] = v_mark and v_cells ->> v_line[3] = v_mark then
      v_won := v_line;
      exit;
    end if;
  end loop;
  select not exists (select 1 from jsonb_array_elements_text(v_cells) c where c = '') into v_full;

  if v_won is not null or v_full then
    update game_sessions set
      state = jsonb_build_object('cells', v_cells, 'last', p_cell, 'last_by', auth.uid(), 'line', to_jsonb(v_won)),
      status = 'finished', finished_at = now(), turn_user = null,
      winner = case when v_won is not null then auth.uid() end
      where id = s.id returning * into s;
    perform public.award_game_coins(s.room_id, s.started_by);
    perform public.award_game_coins(s.room_id, v_other);
  else
    update game_sessions set
      state = jsonb_build_object('cells', v_cells, 'last', p_cell, 'last_by', auth.uid(), 'line', null),
      turn_user = v_other
      where id = s.id returning * into s;
  end if;
  return s;
end $$;

revoke execute on function public.ttt_move(uuid, integer) from public, anon;
grant execute on function public.ttt_move(uuid, integer) to authenticated;
