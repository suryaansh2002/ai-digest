# Issue #22 — Phase 1 review

**Review A approved by the user; Phase 1 complete.** The user requested committing/pushing this checkpoint and beginning Phase 2, keeping resource and token usage low.
Same `feature/22-shared-object-interactions` branch, based on main `aa6e303`.
No production catalogue, assets, audio engine, schema or gameplay changes.

## Open the results

Open [the self-contained gallery](issue-22/phase-1/index.html) directly in a browser (from VS Code, Reveal in File Explorer, then open `index.html`). No server, Docker, account or extension is required. It makes no network requests and does not autoplay audio.

- Select an object, **Turn on**, then **Play animation** for fireplace/TV/player motion.
- For music: select **Oak record player → Turn on → Listen here**. Try Calm, Playful and Evening. Changing tracks stops this review audition; press Listen again. Production's approved design may follow a confirmed change only on an already-listening phone.
- Select **Little upright piano** to try C/E/G. The switch cue has a separate audition button.
- Try **Flip**, **Reduce motion**, all eight characters and the nearby hint. Reduced motion is also initialized from the device preference.
- Music starts at **30% volume**. Stop listening, mute, hide or close the page to stop sound. Closing the file tab is the only shutdown action needed.

Static proof: [OFF/ON overview](issue-22/phase-1/overview.png), [three channels and all characters](issue-22/phase-1/channels.png), [motion contact strip](issue-22/phase-1/motion.gif).

The gallery is an isolated Canvas/HTML design proof. Its partner labels are a simulation, not real Realtime or browser/device evidence. Canvas art does not prove later Phaser placement, depth or touch behaviour.

## Coverage and asset audit

| Candidates | Source / status | Coverage |
|---|---|---|
| Cream lamp, Blue lamp, Brick fireplace | Crops from committed LimeZu interior sheet; retain existing non-commercial terms | Three existing items, front and horizontal flip |
| Dining tripod, Cream reading, Compact reading, Wide-shade floor lamps | Committed prepared Bitglow kitchen decorations; retain custom permission in `issue-2/licenses/bitglow.txt` | Four existing items, front and horizontal flip |
| Walnut TV, Oak record player, Little upright piano | Original pixel recipes in `frontend/scripts/build_object_review.py`; no source-pack downloads | Three new candidates, front and horizontal flip |
| Aquarium, cosy scenery, fictional programme | Original four-frame pixel drawings in the same generator; no third-party footage/programme branding | Three channel choices |
| Calm, Playful, Evening | Original procedural note sequences/synthesis in the generator; no recordings, soundfonts or third-party music | Three distinct eight-second mono WAV loops |
| Piano C/E/G, switch cue | Original procedural synthesis | Three 0.8-second notes and one 0.12-second cue |
| Eight current character looks | Existing LimeZu-derived/Ordinary Bumblebee artwork, unchanged | Actual down-facing idle crops; both families in the gallery |

Total: **10 objects, 20 front/flip views, eight characters**. All seven current scoped items have only rotation 0 in the actual catalogue; the exporter fails if native coverage changes without reviewing the proof. Missing side views stay outside this phase. Other fixtures such as wall sconces are outside the six specifically approved lamps; this does not claim every light-looking object now works.

Each lamp has its own candidate glow anchor, colour and radius. The fireplace source already has a painted flame: its OFF candidate replaces only the firebox with extinguished logs, while ON adds a bounded original flame/glow. These are derived review images, not changes to the source sheet.

## Proposed prices and dimensions

| New object | Proposed coins | Proposed footprint |
|---|---:|---|
| Walnut TV | 120 | 2 × 2 tiles |
| Oak record player | 90 | 2 × 2 tiles |
| Little upright piano | 160 | 3 × 2 tiles |

The exporter reads the actual `priceBand` from `economy.ts` (currently 15–180 for indoor furniture); generation rejects out-of-band proposals. Original transparent drawing cells are 48 × 44 pixels, including padding/overhang. Placement/collision acceptance is deferred to the production integration. Existing prices are unchanged. New prices and footprints need approval.

## Resource and sound budget

- Reuses installed TSX, Pillow 13 and Node; no installation, download, external service or paid generation.
- Seven WAVs total **848,948 bytes (~829 KiB)**; three music clips are 256,044 bytes each. Hard candidate budget: 900,000 audio bytes. Every clip has measured nonzero RMS and peak 0.65, with zero-valued boundary samples.
- The self-contained page is about 1.3 MB. Separate WAVs duplicate its embedded auditions for convenient review; generated review outputs total about 2.2 MiB. Exact bytes/hashes are in [evidence.json](issue-22/phase-1/evidence.json).
- **Production/PWA added bytes: zero** at this phase. Later packaging must measure runtime/precache impact rather than treating these WAVs as already approved production media.
- One lazy HTML audio player, one opt-in 4 Hz animation timer, and at most one bounded 180 ms switch fade. Nothing animates or creates an audio player on initial load. Hide/exit clears work; returning never resumes sound.

## Checks actually run

- Actual catalogue exporter and its `--check`: seven existing items, 14 native views/flips, eight characters; hashes pin the source files/sheets and economy band.
- Generator and `--check`: all 12 outputs reproduced byte-for-byte; input hashes, allowed geometry/anchors, price band and audio budget validated.
- **Ten distinct offline Node behavioural checks**: initial silence/work, power/media no-autoplay, one player, mute/zero volume, page hide, reduced motion, note cleanup, PCM levels/boundaries, power-OFF cleanup and short note expiry.
- The initial eight passed. After cleanup changes, only the five affected/new lifecycle checks ran (three retained checks plus two new), all passing. Unaffected completed checks were not repeated.
- Ruff and targeted Prettier checks; generated PNGs visually inspected. Final artifact structure/hash validation recorded separately.

No browser, speaker playback, actual Phaser, database, full app suite, server or Docker was started. Native audio/touch and physical iPhone approval remain unverified. Pixel/PCM checks do not replace listening to the candidates.

## Reproduce without services

From the repository root (PowerShell):

```powershell
Push-Location frontend
./node_modules/.bin/tsx.cmd scripts/export_object_review.ts
Pop-Location
./art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_object_review.py
```

Append `--check` to compare instead of write. For targeted gallery behaviour:

```powershell
node --test frontend/scripts/tests/object-review.test.cjs
```

Source recipes: `frontend/art/interactive-objects-review.json` and `.html`; generated files live only in `docs/issue-22/phase-1/`. Edit the sources, not the generated gallery.

## Approval checkpoint

- [x] All six lamp glows and fireplace OFF/ON/flame approved with the Phase 1 result.
- [x] TV/player/piano style and three channel animations approved.
- [x] Three music loops, piano notes, switch cue and 30% starting volume approved.
- [x] Hint, control wording, both character styles, flips and reduced motion approved.
- [x] Proposed new-object prices/footprints accepted for the next implementation phases.

**Phase 2 is now authorised:** secure, versioned shared power/channel/track state and offline compatibility. Approval of this gallery does not substitute for later native-browser/Phaser/iPhone verification.
