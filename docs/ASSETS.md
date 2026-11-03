# Assets and licences

Record every pack here before using it. Raw packs live in `art/raw/` (git-ignored). Nothing is wired into the app yet.

## Downloaded (CC0)
| Pack | Author | URL | Licence | Credit | Used so far |
|---|---|---|---|---|---|
| Roguelike Indoor pack (~480 16x16 sprites) | Kenney | https://opengameart.org/content/roguelike-indoor-pack | CC0 | optional | none |
| Roguelike/RPG pack (1,700+ 16x16 tiles) | Kenney | https://opengameart.org/content/roguelikerpg-pack | CC0 | optional | none |
| [Free Sample] 16x16 Pixel Forest Animal Pack, top-down | inkBubi | https://opengameart.org/node/185579 | CC0 (license.txt in pack) | optional | none |

The free forest animal sample contains only 4 animals: fox, frog, owl, squirrel (idle and run, 4 directions, per-frame PNGs plus a sheet). Fox and frog match our species list.

## itch.io (not downloaded; needs a manual click)
### LimeZu Modern Interiors [16x16] - https://limezu.itch.io/moderninteriors
**Downloaded:** free v2.2 in `art/raw/limezu-modern-interiors-free/` (about 1% of the full pack: Interiors_free and Room_Builder_free sheets in 16/32/48px, characters Adam, Alex, Amelia, Bob with idle/run/sit/phone sheets). Its LICENSE.txt: **non-commercial use only; editing allowed for non-commercial use; no commercial use, no reselling.** Fine for this private project; do not make it public/commercial with this version.
- Free version: roughly 3% of the pack (9 floors, 8 wallpapers, generic interiors, 4 characters); the page's licence text for it is private/testing use only (per the spec; the page text I fetched only spells out the complete-version licence).
- Complete version (pay at least $1.50, verify): use in commercial or non-commercial projects, edit allowed, **no reselling or redistribution**, **credit required** linking to the itch page.
- Style: warm, detailed 16x16 interiors, rich furniture, a modular character generator (100+ outfits, 200 hairstyles). Best match for the Peeps-like mood.
- Action: see checklist below.

### Pet packs
Per the updated spec (18.3), pets come only from inkBubi's CC0 sample (above). The itch.io animal packs (seethingswarm series, paid, probably side-view) are **not used**. Purrfectly Free Pixel Cats has no licence text on its page, so it is also not used.

## Pet species plan (from the inkBubi sample)
The sample contains **5 animals**: **doe** (deer), **fox**, **frog**, **owl**, **squirrel** (the folder is spelled `squirle`). Each has idle and run, 4 directions, 4 frames, with per-animal frame sizes (sheets from 192x63 to 328x132) and a `durations.txt` (idle 300ms/frame, run 150ms/frame).

Colour variants are extra `pet_species` rows made by a palette-swap script (CC0 allows modification; to be written in Phase 5 so it can be re-run). Proposed weights, 100 total:

| Rarity | Species rows (weight) | Total |
|---|---|---|
| common | dog 22, fox 16, squirrel 12, frog 10, doe 10 | 70 |
| uncommon | owl 10, fox_snow 5, frog_blue 5, squirrel_grey 5 | 25 |
| rare | doe_golden 2, owl_midnight 2, fox_shadow 1 | 5 |

Rows whose sprite does not exist yet must not be hatchable. The **dog** is original art made for this project (not from any pack, so no licence to track): its generator and sheet are in `art/original/dog/` and `frontend/scripts/process_pets.py` copies the sheet in (migration `0009_dog.sql` adds it as the most common pet). There is no cat, bunny, panda, slime or axolotl; slimes and eggs get code-drawn placeholders. The earlier spec species list (kitten, puppy, bunny...) is replaced by this one.

## Manual checklist
1. LimeZu free: open https://limezu.itch.io/moderninteriors, click Download Now on the free version, save the zip's contents to `art/raw/limezu-modern-interiors-free/`. Buy the full version before the first public deploy.

## Memory match cards
The eight card pictures (heart, star, moon, sun, leaf, drop, bolt, mushroom) are **original 8x8 pixel art made for this project**, drawn as pixel strings in `frontend/src/features/games/MemoryMatch.tsx` and coloured with the theme tokens. No pack, so no licence to track.

## Tic-tac-toe marks
The X and O are **original 8x8 pixel art made for this project**, drawn as pixel strings in `frontend/src/features/games/TicTacToe.tsx`. No licence to track.

## Word guess word lists
Two lists, both built by `frontend/scripts/make_words.py` and kept out of the app's first load:
- **Answers** (`backend/supabase/data/word_answers.txt`, 672 common five-letter words): hand-curated for this project. Copied into migration 0019; a test keeps the two identical. The list lives only in the database, never in the client.
- **Valid guesses** (`frontend/src/data/validWords.ts`, about 14,000 words): five-letter words from Webster's Second International (`web2`, public domain per its distribution README), plus regular inflections, the answers, and a short list of modern words (email, emoji, sushi and similar).

## Fonts
Pixelify Sans (OFL) and Inter (OFL), self-hosted via @fontsource.

## Files in use (frontend/public/assets/limezu)
- `room_builder.png` (LimeZu Room_Builder_free_16x16): wall and floor tiles.
- `characters/{GuyBlonde,GuyBrunette,GirlBlonde,GirlBrunette}_{idle_anim,run}.png`: the LimeZu free characters Alex, Bob and Amelia with the hair recoloured (and a blue top on the brunette girl) by `frontend/scripts/make_characters.py`; editing is allowed for non-commercial use. Adam is no longer offered.
Copied by `frontend/scripts/process_art.py`. Licence: non-commercial only.

## Pets in use (frontend/public/assets/pets)
inkBubi sample (CC0): doe, fox, frog, owl, squirrel, rebuilt as 8-row sheets by `frontend/scripts/process_pets.py`. Colour variants (fox_snow, frog_blue, squirrel_grey, doe_golden, owl_midnight, fox_shadow) are palette swaps of those (CC0 permits modification). Eggs are an emoji placeholder; no slime yet.
