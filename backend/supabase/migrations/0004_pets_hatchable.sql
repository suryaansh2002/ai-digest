-- Sprites for all 11 species now exist (frontend/scripts/process_pets.py), so they can hatch.
update public.pet_species set hatchable = true;
