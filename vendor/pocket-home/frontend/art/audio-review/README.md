# Sound audition inputs

## Aj_ inputs

These three unmodified WAV inputs are **review alternatives**, not production
game assets. `sources.json` pins filenames, archive/member hashes, author and
source/licence links. The generator verifies each input before using it.

- Author: **Aj_**.
- Source: [Bird,cricket,frog and mosquito sounds](https://opengameart.org/content/birdcricketfrog-and-mosquito-sounds).
- Licence shown on the creator's submission, checked 2026-11-04:
  [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
- Inputs: `bird.wav`, `birdNight.wav`, `frog.wav` from `birdsCrickets.zip`.
- They are synthesized animal effects made with as3sfxr, not field recordings.
- Preview changes: downmix/resample to mono PCM16 at 24 kHz and balance levels.
  Preserve this provenance if a candidate is later selected for the game.

The original procedural review sounds are generated from project recipes in
`frontend/scripts/audio-review/options.ts`. No pack is needed to rebuild those.
The full downloaded archive remains ignored under `art/raw/`.

From `frontend/` with the supported Node version:

```powershell
npm.cmd exec -- tsx scripts/build-sound-review.ts
npm.cmd exec -- tsx scripts/build-sound-review.ts --check
```

The generator writes the self-contained HTML and measured-level manifest under
`docs/issue-3/`. It never plays audio or starts a server/browser. The separate
`check-sound-review.ts` starts one temporary muted Chromium process and requires
the user's process permission; it closes its browser in `finally`.

## Kenney scouting inputs

The 2026-11-04 scout adds 17 UI/foley alternatives from the creator-published
[Interface Sounds](https://opengameart.org/content/interface-sounds) and
[50 RPG sound effects](https://opengameart.org/content/50-rpg-sound-effects)
downloads. Their embedded CC0 grants are retained in
`kenney-interface-LICENSE.txt` and `kenney-rpg-LICENSE.txt`.

`kenney-scout.json` records selections and exact archive hashes. `sources.json`
records per-file authors, source URLs, original OGG/member hashes and derived
WAV hashes. Kenney inputs are decoded/downmixed/resampled to mono 24 kHz PCM16;
they are not unchanged copies of the original OGG files. The preview then balances
their levels, using the same checks as the previously approved sounds.

The optional `import_kenney.py` rebuilds those source WAVs from the two ignored
downloaded archives using the existing numpy/soundfile environment. Versions are
recorded in the manifest. No dependencies were installed for this research.
Ordinary preview/app builds do not need Python, soundfile or the archives.
The latest generator writes `sound-scout-levels.json`; the previous 69-clip
`sound-review-levels.json` remains a historical evidence record.
