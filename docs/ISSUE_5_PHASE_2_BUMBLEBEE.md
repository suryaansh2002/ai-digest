# Issue #5 Phase 2: Ordinary Bumblebee archive audit

Date: 2026-11-05. Branch: `feature/5-wardrobe-sprite-research`.

Status: selected-candidate archive inspection and offline evidence complete.
The user chose Ordinary Bumblebee for investigation and authorized Phase 2.
The user subsequently authorized moving into
[Phase 3 proofs](ISSUE_5_PHASE_3_PROOFS.md); production size/timing acceptance
remains a visual review decision.
Nothing has been registered in the app, saved to profiles or changed in gameplay.

## The result in simple terms

The free pack really contains separate character parts. It is a good candidate
for skin, hair, eye-colour and clothing choices. Its core idle/walk/run files
cover all four directions. It does not supply multiple body builds or face
sculpting; advanced sliders remain [#63](https://github.com/suryaansh2002/pocket-home/issues/63).

Its drawings and animation layout differ from our current characters. The next
proof must check size, name-label spacing and animation timing before choosing
how to adapt the renderer. We must not squeeze it into the old sheets by cropping
hair or pretending four source frames are six distinct drawings.

```mermaid
flowchart LR
    A[Free ZIP] --> B[Separate body, eyes, hair and clothes]
    B --> C[Phase 2: inspect the real files]
    C --> D[Review these findings]
    D --> E[Phase 3: combine a few looks and compare them]
```

## Review artifacts

- [Available source parts](issue-5/bumblebee/source-options.png): all five body
  palette rows, 25 hair rows, four eye rows and 53 clothing rows. These are
  uncombined front-idle cells, not finished character proofs. Checkerboards
  expose transparent space and light-coloured pieces.
- [Core directions](issue-5/bumblebee/core-directions.png): body row 0, every
  idle/walk/run frame at native scale, plus the first frame at 2x.
- [Full inventory](issue-5/bumblebee/inventory.json): every PNG's hash, layout,
  bounding boxes and transparent-cell coordinates.
- [Embedded CC0 notice](issue-5/bumblebee/License_CC0.txt) and
  [source evidence](issue-5/bumblebee/source.json).

These are offline source references, not renderer tests or physical-device
screenshots. Reviewing one front frame does not establish that every possible
combination has correct overlap in every direction/action.

## Exact source and permission evidence

Creator: Ordinary Bumblebee. The
[official page](https://ordinary-bumblebee.itch.io/customizable-character-pack)
was rechecked on 2026-11-05 and identifies the free pack as CC0. The downloaded
`License_CC0.txt` independently contains a CC0 public-domain dedication and
permission for copying, modification and distribution, including commercial use.
The original notice is preserved byte-for-byte; we still record creator credit
and provenance even though CC0 does not require attribution. A path-specific
Git attribute preserves the embedded notice's original line endings/whitespace so its
fingerprint also survives a fresh checkout.

| Evidence | Observed value |
| --- | --- |
| Original filename | `32x32 Customizable Character Pack.zip` |
| Explicit pack version | None; use the content fingerprint |
| Archive size | 716,281 bytes |
| Archive SHA-256 | `06520a1bee81f59742d440ba157df0e2988582642da4a5ea5ae23be563680f01` |
| Embedded notice SHA-256 | `1a2425e266ac252e06e0bed5d3a4e3930128953d2a773b79b3b467aed8db3e34` |
| Contents | 188 RGBA PNGs, one text notice, 42 directory entries |
| Uncompressed file bytes | 751,838 bytes, including 751,416 PNG bytes |
| Raw location | Ignored `art/raw/issue-5-research/bumblebee-customizable-character-pack.zip` |

Acquired through the creator's anonymous zero-cost download option. No payment,
account creation or installer was needed. The archive was read in memory without
extracting or executing its contents; no other file types were found. Only
derived CC0 review contact sheets, the notice and audit metadata are committed.
The raw pack remains ignored. Other shortlisted packs remain page-checked leads;
their archives were not downloaded after the user selected Bumblebee.

## Confirmed choices and gaps

Rows refer to zero-based positions in each source sheet. They are internal
source coordinates, not proposed public IDs or final picker labels.

| Layer | Actual rows per direction/action | What the rows provide |
| --- | --- | --- |
| Body | 5 | One base silhouette in five skin palettes; no body-build selector |
| Hair | 25 | Five advertised hairstyles in five colour variants |
| Eyes | 4 | Eye-colour variants; no back-facing eye file, as expected for eyes facing away |
| Tops | 29 | Top variants, including colour variations |
| Bottoms | 14 | Bottom variants, including colour variations |
| Shoes | 10 | Shoe variants, including colour variations |

The **53 clothing options** are 29 top + 14 bottom + 10 shoe rows, not 53
different full outfits or necessarily 53 distinct garment shapes. The rows are
consistent across the core actions/directions. Each existing core layer cell is
nonempty: **69 sheets and 4,128 cells** checked for idle/walk/run.

The five body palette rows share identical alpha geometry across the core
directions/actions, confirming that they are colour choices rather than builds.
One hair variant needs visual QA: Run/Front row 6 differs from its style group's
row 5 by 16 alpha pixels across the sheet. The other checked hair colour rows
share their group's alpha geometry. Do not assume every hair colour can be
recreated by a palette-only swap or silently repair the original artwork.

No separate body-proportion, face-shape, eyebrow, beard, glasses or hat layer
was found. Do not advertise those controls using this pack alone. Some details
may be barely visible at room scale; Phase 3 must demonstrate their usefulness.

## Frames and naming

Each source cell is **32 x 32 pixels**. Directions are separate PNGs; rows select
appearance variants and columns select animation frames. Map `Right → right`,
`Back → up`, `Left → left`, `Front → down` before preparing a runtime sheet.

| Action | Frames per direction | PNG files | Findings |
| --- | --- | --- | --- |
| Idle | 4 | 23 | Core layers present; no transparent cells |
| Walk | 4 | 23 | Core layers present; no transparent cells |
| Run | 4 | 23 | Core layers present; no transparent cells |
| Interact | 3 | 23 | Source action exists; no transparent cells, but semantics/overlaps not proved |
| Jump | 3 | 23 | Source action exists; no transparent cells, not a new game behaviour |
| Hurt | 3 | 23 | 204 transparent layer cells; body has a red middle-frame flash, so missing overlays may be intentional |
| Punch | 5 | 23 | Source action exists; no transparent cells, not a new game behaviour |
| Sword | 5 | 27 | Four extra two-row sword sheets; ten transparent clothing cells and one unresolved filename |

Files have **no timing metadata or animation guide**. Do not claim source FPS.
Transparent optional-action cells are observations, not confirmed art defects:
for example, closed eyes and flash frames can legitimately omit overlays.
Idle/walk/run have no such gaps. Optional actions need their own review before use.

Two filename details require explicit handling:

- The Idle back-facing top file is `Clothing_Top_Idle_Back-Sheet.png` (singular).
  Its layout agrees with the other core top sheets; the audit handles this alias.
- `Clothing_Short_Sword_Front-Sheet.png` contains ten rows of shoe-like pixels.
  Its intended role and blank last-frame cells remain unresolved. The audit
  labels it `unresolved_clothing` instead of silently registering it as shoes.

No sit, sleep, pat or throw action is named in this pack. The generic Interact
action does not establish those poses, particularly for #21/#61.

## Fit with the current game

| Concern | Current game | Bumblebee / implication for the proof |
| --- | --- | --- |
| Canvas cell | 16 x 32 | 32 x 32: preserve the native cell until the proof establishes safe framing |
| Directional cycle | Six frames | Four frames for idle/walk/run: use an explicit descriptor/adapter in the isolated proof |
| Body pixels | Current shipped frame bounds span at most y=9..32 | Bumblebee body can be 28 pixels tall; hair extends to y=1 in run, with feet reaching y=32 |
| Width | Frame is 16 pixels wide | Core body fits x=8..24, but hair spans x=6..26; a centred 16-pixel crop clips hair |
| Feet origin | Bottom-centre at `(x, y + 8)` | Keep the same world feet anchor and unchanged tile collision/reach |
| Name/ring | Fixed offsets/depth in Avatar | Check label clearance above taller hair and furniture overlaps |
| Movement | 56 world pixels/second | Keep movement independent of frame count or visual size |

For Phase 3, propose a **review-only** animation descriptor: frame width/height,
direction-to-row mapping, frames per action and explicit playback rate. Current
characters retain their existing descriptor. The trial must remain separate from
production loading and `CHARACTERS`; this is not approval for a renderer rewrite.
Do not generate extra frames by interpolation or import arbitrary stretching.

An initial timing comparison could preserve current loop durations: four idle
frames at 4 fps gives the existing one-second cycle; four run frames at 8 fps
gives the existing half-second cycle. These are proposed audition settings,
not authored timing or accepted production rates. Also compare perceived speed
and foot sliding before choosing rates.

Preparing four directions x four frames x 32 x 32 RGBA pixels requires **64 KiB
per action**, or **128 KiB for idle + run per look**, before browser/GPU overhead.
Loading every source sheet/variant/action would represent about **41.8 MiB of
base RGBA pixels** despite the small ZIP. These are arithmetic estimates, not
measured runtime memory. Prepare only selected looks and keep a bounded cache;
never preload all combinations or regenerate on each walking frame.

## Verification and checkpoint

- [x] Match the creator's current CC0 statement with the embedded notice.
- [x] Pin archive/notice hashes and inventory all 188 PNGs.
- [x] Verify source dimensions, row counts, directions and frame counts.
- [x] Verify all 4,128 core layer cells are nonempty.
- [x] Document optional transparent cells, absent controls and naming anomalies.
- [x] Compare body/hair palette geometry and record the one core hair discrepancy.
- [x] Produce and visually inspect both source-reference contact sheets.
- [x] Rebuild deterministically; pass audit `--check`, Python style and document checks.
- [x] M2: user authorized proceeding with the native-layout Phase 3 proof scope.

From the repository root, using the existing pinned Pillow 13.0.0 environment:

```powershell
art/raw/.venv-art/Scripts/python.exe frontend/scripts/audit_bumblebee.py
art/raw/.venv-art/Scripts/python.exe frontend/scripts/audit_bumblebee.py --check
backend/.venv/Scripts/python.exe -m ruff check frontend/scripts/audit_bumblebee.py
backend/.venv/Scripts/python.exe -m ruff format --check frontend/scripts/audit_bumblebee.py
```

To reproduce elsewhere, obtain the named free ZIP from the creator page using
the zero-cost download option and put it at the ignored raw path above, or pass
`--archive <path>`. The tool rejects a changed archive or embedded notice; it
reads image/text data only and writes four files under `docs/issue-5/bumblebee/`.
`--check` writes nothing. No runtime dependencies were installed or changed.
`source.json` separately records the current primary-page check.

No app/browser/Docker services, speaker output or physical-device checks were
used. Full renderer/cache tests and physical iPhone acceptance are not claimed.
The full pre-PR gate remains required before any eventual PR.

Next checkpoint: Phase 3 should combine a small selection of person/outfit
choices, show all directions moving alongside the current characters at native,
picker and room scales, and make outfit independence/overlaps visible. The user
reviews those proofs before production creator/persistence work in a later issue.
