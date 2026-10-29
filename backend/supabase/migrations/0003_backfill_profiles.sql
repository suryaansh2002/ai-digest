-- Accounts created before 0001 ran have no profile row; create them.
insert into public.profiles (id, display_name)
select u.id, left(coalesce(nullif(trim(u.raw_user_meta_data->>'display_name'), ''), 'Me'), 40)
from auth.users u
on conflict (id) do nothing;
