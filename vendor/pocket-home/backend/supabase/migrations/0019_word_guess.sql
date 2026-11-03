-- Word guess (issue #19): a shared secret word, six guesses, fewer guesses wins. Every guess is scored on the
-- server, so the answer never reaches a phone: the round only stores a random seed, the answer is looked up
-- from a table no client can read, and a player is shown it only once their own game is over.
--
-- Not tied to the calendar day: the word belongs to the round (the framework's shared round per game), and a
-- new round starts a new word. That keeps replays from reusing a word you already know.

create table public.word_answers (
  id serial primary key,
  word text not null unique check (word ~ '^[a-z]{5}$')
);
-- The list is backend/supabase/data/word_answers.txt (a test keeps them identical). Add new words at the end:
-- the position decides which word a seed maps to.
insert into public.word_answers (word)
select w from unnest(string_to_array('about above actor adult after again agree ahead alarm album alert alike alive allow alone along angel anger angle angry ankle apart apple apron arena argue arise armor array arrow aside asset avoid awake award aware badge bacon baker basic basil beach beard beast begin being belly below bench berry birth black blade blame blank blast blaze bleed blend bless blind blink block blond blood bloom blown blues board boast bonus boost booth bored bound brain brake brand brave bread break breed brick bride brief bring broad broke brown brush build bunch burst buyer cabin cable candy carry carve catch cause chain chair chalk charm chart chase cheap check cheek cheer chess chest chief child chill chose civil claim class clean clear clerk click cliff climb clock close cloth cloud clown coach coast color couch could count court cover crack craft crane crash crawl crazy cream creek crisp cross crowd crown crush curve cycle daily dairy daisy dance dealt death debut decay delay depth dirty donor doubt dozen draft drama drank drawn dream dress dried drift drill drink drive drown eager eagle early earth eight elbow elder elect empty enemy enjoy enter equal error event every exact exist extra faint fairy faith false fancy fault feast fence fever fiber field fifth fight final first flame flash fleet flesh float flock flood floor flour fluid flute focus force forge forth forty forum found frame frank fresh front frost fruit funny ghost giant given glass globe glory glove going grace grade grain grand grant grape grass great green greet grill grind groom group grown guard guess guest guide habit happy harsh heart heavy hedge hello hence honey honor horse hotel house human humor hurry ideal image imply index inner input irony issue ivory jelly jewel joint judge juice juicy kayak knife knock known label labor large laser later laugh layer learn lease least leave legal lemon level light limit linen liver lobby local logic loose lover lower lucky lunch magic major maker maple march marry match mayor meant medal media melon mercy merge merit metal meter midst might minor minus mixed model money month moral motor mount mouse mouth movie music naive naval nerve never newly night noble noise north novel nurse occur ocean offer often olive onion opera orbit order organ other ought outer owner paint panel paper party pasta patch pause peace peach pearl pedal penny phase phone photo piano piece pilot pitch pizza place plain plane plant plate plaza point polar porch pound power press price pride prime print prior prize proof proud prove pulse punch pupil puppy queen quick quiet quilt quite quote radar radio raise rally ranch range rapid ratio reach react ready realm rebel refer relax reply rider ridge right rigid rival river robin robot rocky rough round route royal rural salad sandy sauce scale scare scarf scene scent scope score scout screw sense serve seven shade shake shall shape share shark sharp sheep sheet shelf shell shift shine shirt shock shore short shout shown sight silly since sixth skill skirt sleep slice slide slope small smart smell smile smoke snack snake solar solid solve sorry sound south space spare speak speed spell spend spice spill spine spoon sport spray squad stack staff stage stair stamp stand stare start state steak steam steel steep stick still stock stone stood store storm story stove straw strip study stuff style sugar suite sunny super sweet swift swing sword table taken taste teach teeth thank theme there thick thing think third those three throw thumb tiger tight timer tired title toast today token tooth topic total touch tough towel tower toxic trace track trade trail train trash treat trend trial tribe trick tried troop truck truly trunk trust truth twice twist ultra uncle under union unite unity until upper upset urban usage usual valid value video virus visit vital vivid vocal voice waist waste watch water weigh weird whale wheat wheel where which while white whole whose width woman world worry worth would wound wrist write wrong yacht young youth zebra', ' ')) with ordinality as t(w, i) order by i;

create table public.word_guesses (
  session_id uuid not null references public.game_sessions(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  n smallint not null check (n between 1 and 6),
  guess text not null check (guess ~ '^[a-z]{5}$'),
  pattern text not null check (pattern ~ '^[gyx]{5}$'),
  created_at timestamptz not null default now(),
  primary key (session_id, user_id, n)
);

-- Closed to clients: a partner who could read your guesses and their patterns could work out the word.
-- People see their own guesses through word_state, and everything else only through the functions below.
alter table public.word_answers enable row level security;
alter table public.word_guesses enable row level security;
revoke all on public.word_answers, public.word_guesses from anon, authenticated;

insert into public.games (key, name, kind, higher_is_better)
values ('word_guess', 'Word guess', 'turn', false)
on conflict (key) do update set name = excluded.name, kind = excluded.kind, higher_is_better = excluded.higher_is_better;

-- g = right letter, right place; y = right letter, wrong place; x = not in the word (or used up). Repeated
-- letters follow the usual rule: greens first, then each yellow uses up one remaining copy.
create or replace function public.word_pattern(p_answer text, p_guess text) returns text
language plpgsql immutable set search_path = public as $$
declare res text[] := array['x','x','x','x','x']; left_over int[] := array_fill(0, array[26]); i int; c int;
begin
  for i in 1..5 loop
    if substr(p_guess, i, 1) = substr(p_answer, i, 1) then res[i] := 'g';
    else
      c := ascii(substr(p_answer, i, 1)) - 96;
      left_over[c] := left_over[c] + 1;
    end if;
  end loop;
  for i in 1..5 loop
    if res[i] <> 'g' then
      c := ascii(substr(p_guess, i, 1)) - 96;
      if left_over[c] > 0 then res[i] := 'y'; left_over[c] := left_over[c] - 1; end if;
    end if;
  end loop;
  return array_to_string(res, '');
end $$;

create or replace function public.word_answer_for(p_seed integer) returns text
language sql stable security definer set search_path = public as $$
  select word from word_answers order by id offset (abs(p_seed) % (select count(*) from word_answers)) limit 1
$$;

-- Finishes a score-or-turn round once both members have a score (same rule as submit_score).
create or replace function public.finish_round_if_complete(p_session uuid) returns jsonb
language plpgsql security definer set search_path = public as $$
declare s public.game_sessions; g public.games; a record; b record; v_winner uuid;
begin
  select * into s from game_sessions where id = p_session for update;
  if s.status <> 'active' or (select count(*) from game_scores where session_id = s.id) < 2 then
    return jsonb_build_object('finished', false, 'winner', null);
  end if;
  select * into g from games where key = s.game_key;
  select user_id, score into a from game_scores where session_id = s.id order by created_at, user_id limit 1;
  select user_id, score into b from game_scores where session_id = s.id and user_id <> a.user_id;
  v_winner := case
    when a.score = b.score then null
    when (a.score > b.score) = g.higher_is_better then a.user_id
    else b.user_id end;
  update game_sessions set status = 'finished', finished_at = now(), winner = v_winner where id = s.id;
  return jsonb_build_object('finished', true, 'winner', v_winner);
end $$;

-- One guess. Returns the pattern, and (only when your own game is over) the answer and your score.
create or replace function public.word_guess(p_session uuid, p_guess text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  v_room uuid; s public.game_sessions; v_guess text := lower(btrim(coalesce(p_guess, '')));
  v_answer text; v_pattern text; v_n int; v_solved boolean; v_over boolean; v_score int; v_awarded int := 0; v_round jsonb;
begin
  select room_id into v_room from game_sessions where id = p_session;
  if not found then raise exception 'round not found'; end if;
  if auth.uid() is null or not public.is_room_member(v_room) then raise exception 'not a member'; end if;
  perform 1 from rooms where id = v_room for update;
  select * into s from game_sessions where id = p_session for update;
  if s.game_key <> 'word_guess' then raise exception 'not a word guess round'; end if;
  if s.status <> 'active' then raise exception 'this round is over'; end if;
  if s.expires_at <= now() then raise exception 'this round has expired'; end if;
  if v_guess !~ '^[a-z]{5}$' then raise exception 'invalid guess'; end if;
  if exists (select 1 from game_scores where session_id = s.id and user_id = auth.uid()) then
    raise exception 'already finished';
  end if;
  select count(*) + 1 into v_n from word_guesses where session_id = s.id and user_id = auth.uid();
  v_answer := public.word_answer_for(s.seed);
  v_pattern := public.word_pattern(v_answer, v_guess);
  insert into word_guesses (session_id, user_id, n, guess, pattern) values (s.id, auth.uid(), v_n, v_guess, v_pattern);
  v_solved := v_pattern = 'ggggg';
  v_over := v_solved or v_n >= 6;
  if v_over then
    v_score := case when v_solved then v_n else 7 end; -- a miss counts as 7, worse than any win
    insert into game_scores (session_id, room_id, user_id, score, details)
      values (s.id, s.room_id, auth.uid(), v_score, jsonb_build_object('guesses', v_n, 'solved', v_solved));
    v_awarded := public.award_game_coins(s.room_id, auth.uid());
    v_round := public.finish_round_if_complete(s.id);
  end if;
  return jsonb_build_object(
    'n', v_n, 'pattern', v_pattern, 'solved', v_solved, 'over', v_over,
    'score', v_score, 'answer', case when v_over then v_answer end,
    'awarded', v_awarded, 'round_finished', coalesce((v_round ->> 'finished')::boolean, false),
    'winner', v_round -> 'winner');
end $$;

-- The caller's own progress in a round: their guesses and patterns, and the answer once they are done.
create or replace function public.word_state(p_session uuid) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare s public.game_sessions; v_over boolean; v_score int;
begin
  select * into s from game_sessions where id = p_session;
  if not found then raise exception 'round not found'; end if;
  if auth.uid() is null or not public.is_room_member(s.room_id) then raise exception 'not a member'; end if;
  if s.game_key <> 'word_guess' then raise exception 'not a word guess round'; end if;
  select score into v_score from game_scores where session_id = s.id and user_id = auth.uid();
  v_over := v_score is not null;
  return jsonb_build_object(
    'guesses', coalesce((select jsonb_agg(jsonb_build_object('guess', guess, 'pattern', pattern) order by n)
                           from word_guesses where session_id = s.id and user_id = auth.uid()), '[]'::jsonb),
    'over', v_over, 'score', v_score,
    'solved', coalesce(v_score between 1 and 6, false),
    'answer', case when v_over then public.word_answer_for(s.seed) end);
end $$;

revoke execute on function public.word_pattern(text, text), public.word_answer_for(integer), public.finish_round_if_complete(uuid) from public, anon, authenticated;
revoke execute on function public.word_guess(uuid, text), public.word_state(uuid) from public, anon;
grant execute on function public.word_guess(uuid, text), public.word_state(uuid) to authenticated;
