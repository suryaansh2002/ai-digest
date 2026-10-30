-- Adds the dog (original art) as the most common pet, and re-balances the common tier to keep the
-- odds at 70 / 25 / 5. Upsert of the whole species table so this file is the current source of truth.
insert into public.pet_species (key, display_name, rarity, weight, hatchable) values
  ('dog',            'Dog',             'common',   22, true),
  ('fox',            'Fox',             'common',   16, true),
  ('squirrel',       'Squirrel',        'common',   12, true),
  ('frog',           'Frog',            'common',   10, true),
  ('doe',            'Doe',             'common',   10, true),
  ('owl',            'Owl',             'uncommon', 10, true),
  ('fox_snow',       'Snow fox',        'uncommon',  5, true),
  ('frog_blue',      'Blue frog',       'uncommon',  5, true),
  ('squirrel_grey',  'Grey squirrel',   'uncommon',  5, true),
  ('doe_golden',     'Golden doe',      'rare',      2, true),
  ('owl_midnight',   'Midnight owl',    'rare',      2, true),
  ('fox_shadow',     'Shadow fox',      'rare',      1, true)
on conflict (key) do update set
  display_name = excluded.display_name, rarity = excluded.rarity, weight = excluded.weight, hatchable = excluded.hatchable;
