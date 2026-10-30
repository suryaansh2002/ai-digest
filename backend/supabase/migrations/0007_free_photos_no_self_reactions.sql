-- 1) Daily photos have no prompt any more: people post any photo from their day.
--    prompt_key stays (old posts have one); new posts just get 'free'.
alter table public.quest_posts alter column prompt_key set default 'free';

-- 2) You can't react to your own post (the author still sees the reactions on it).
drop policy "react as self" on public.reactions;
create policy "react to partner posts" on public.reactions for insert to authenticated
  with check (user_id = auth.uid() and exists (
    select 1 from public.quest_posts p
    where p.id = post_id and public.is_room_member(p.room_id) and p.user_id <> auth.uid()));
