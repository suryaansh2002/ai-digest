# Issue #5 Phase 4: regressions, coverage and resource checks

Date: 2026-11-05. Branch: `feature/5-wardrobe-sprite-research`.

Status: Phase 4 implementation and verification complete. The user approved the
temporary browser checks; Chromium and WebKit passed sequentially and their owned
services stopped. The user subsequently authorized Phase 5 after these results;
final visual acceptance remains open.
The user authorized Phase 4 and pushing Phase 3; `2a7705f` is pushed.
[Phase 5's recommendation](ISSUE_5_PHASE_5_RECOMMENDATION.md) is now prepared.
Production character IDs/assets/data remain unchanged.

## Regression coverage

The [wardrobe art tests](../frontend/scripts/tests/test_wardrobe_art.py) run with
synthetic PNG layers and committed review artifacts. They do not require raw
packs, downloads, a database or a browser. There are **26 wardrobe tests**, now
included in `npm run test:art` alongside the nine existing room exporter tests.

The tests cover strict recipe versions/layout/row types, malformed structures,
labels and path-like IDs, comparison groups, exact crop rows and frame order,
alpha blending and occlusion, missing/misaligned layers, missing source files,
source fingerprints, oversized input, RGBA mode, independence of person/outfit
edits, source-image reuse, committed proof hashes, bounds of all 256 prepared
frames, and the eight legacy image fingerprints.

Pixel cases include black alpha-only changes, changes to RGB under transparent
pixels, and partially transparent masks. Expected pixels come from small known
fixtures, not from copying the compositing implementation into the test.

Shared operations are extracted into
[wardrobe_art.py](../frontend/scripts/wardrobe_art.py). The builder uses those
same tested operations. Existing generated images/manifest reproduce without
changes; source artwork has not been repaired or restyled.

```mermaid
flowchart LR
    A[Malformed recipe or wrong source] --> B[Reject before output]
    C[Valid source rows] --> D[Crop and compose native pixels]
    D --> E[Check frames and independence]
    E --> F[Bounded renderer/resource verification]
```

## Prototype defects fixed

| Finding | Change |
| --- | --- |
| Python equality accepted boolean/decimal layout metadata as integers | Require actual integers for version, dimensions, frame counts and audition rates |
| Missing/wrong recipe structures could raise incidental KeyError/TypeError | Validate known fields, structures, rows and meaningful comparison groups with clear errors |
| Pillow can silently pad an out-of-range crop | Check source grid, RGBA mode, row bounds and nonempty core frames before cropping |
| Recipe allowed 9–12 samples although review boards have eight slots | Enforce an eight-sample review limit, with a regression against overflow |

These are research-tool defects, not fixes to the production game. The limit is
for this review board; it is not a product limit on character options. The pack's
known hair discrepancy and optional action gaps remain documented source limits.

## Broader source/composition matrix

[Coverage evidence](issue-5/phase-4/coverage.json) records **178 combinations and
5,696 core frames** across both actions, all directions and all four frames.
Every source row is represented: five skin palettes, 25 hair rows, four eye rows,
29 tops, 14 bottoms and ten shoes (**87 source rows**).

The matrix combines one-factor row coverage with 96 additional hair/collar/
shorts/shoes cases. It runs in 36 batches, each at most eight looks, retaining
person/outfit independence witnesses. It checks nonempty frames, horizontal/top
margins, bounds and stable hashes. It does not visually approve those 178 looks
or claim exhaustive coverage of millions of combinations. M3's eight rendered
looks remain the human visual review set.

## Offline measurements

[Recorded preparation measurements](issue-5/phase-4/preparation-measurements.json)
come from seven fresh calls to prepare the eight samples on this Windows/Python
machine. The filesystem may already be cached. Each call validates/reads the
archive, decodes selected source sheets, composes the samples and encodes the
16 PNGs; it excludes GIF/contact-sheet creation and browser loading.

| Observation | Result |
| --- | --- |
| Median preparation | 41.43 ms |
| Observed range | 40.55–67.68 ms |
| Source PNGs decoded per call | 46 |
| Reuses of those decoded sheets within the call | 322 |
| Source base RGBA pixels decoded | 10.75 MiB |
| Prepared sample PNG bytes | 40,039 bytes |
| Prepared base RGBA pixels | 1 MiB across eight looks; 128 KiB per idle/run look |
| Python `tracemalloc` peak | 1,401,322 bytes; Python-tracked allocations only |

The traced peak excludes some Pillow native allocations and all browser/GPU
memory; it is not total process memory. Base pixel bytes are arithmetic over
decoded dimensions, not a claim about GPU allocation. These are observations,
not performance gates or estimates for an iPhone.

The proof intentionally preloads eight prepared looks. This phase verifies the
fixed set and release behaviour; it does not implement or measure a production
LRU cache. Future production work should prepare only displayed looks and choose
an eviction/pinning policy with tests for self/partner use and missing assets.

## Browser results

The [renderer suite](../frontend/art-e2e/wardrobe.spec.ts) now has seven checks per
engine. Three additions inspect all 256 native frames, repeatedly switch samples
and measure resources/next-frame latency, and exercise all four legacy choices.
The proof has a paused-frame selector and a read-only resource snapshot for this
verification. This is separate from the product UI.

All seven checks passed in each engine on runtime commit `bba36aa`. The
[browser evidence](issue-5/phase-4/browser-evidence.json) records versions,
artifact fingerprints and measured results. Each engine inspected all 256 native
frames and cycled through 48 appearance selections without additional image/HTTP
requests or growth in the tracked resource set.

| Observation | Chromium | WebKit |
| --- | --- | --- |
| Checks passed | 7 | 7 |
| Textures during repeated changes | 30 | 30 |
| Prepared sample textures / base RGBA pixels | 16 / 1 MiB | 16 / 1 MiB |
| Registered animation keys | 96 | 96 |
| Connected canvases | 1 | 1 |
| Median change-to-next-frame observation | 16.55 ms | 16 ms |
| 95th percentile / maximum observation | 17.7 / 18.5 ms | 25 / 31 ms |
| Textures / animations / canvases after disposal | 0 / 0 / 0 | 0 / 0 / 0 |
| Render loop after disposal | Stopped | Stopped |

The timing includes scheduling from the change event to the next
`requestAnimationFrame`; it is not isolated composition time, an FPS benchmark
or a phone latency guarantee. Total source pixel arithmetic stayed at 4,348,936
bytes in both engines. These Phaser Canvas registry/dimension observations do
not measure JavaScript heap or GPU memory and do not verify WebGL or a physical
iPhone. Idempotent disposal released the tracked resources and removed the canvas.

Raw snapshots: [Chromium](issue-5/phase-4/chromium/phase-4-resources.json),
[WebKit](issue-5/phase-4/webkit/phase-4-resources.json).
Captured frames were visually inspected:
[Chromium](issue-5/phase-4/chromium/phase-4-frame-detail.png),
[WebKit](issue-5/phase-4/webkit/phase-4-frame-detail.png).
Their native scaling differs with engine device pixel ratio. User acceptance of
art style, character size, timing and the name-spacing alternative remains open.
The temporary runner-owned Vite servers and browser jobs stopped; port 4179 is
closed. No persistent preview was started.

## Verification results

| Check | Result |
| --- | --- |
| Art unit tests | 35 pass: 26 wardrobe + nine room exporter |
| Front-end unit suite | 861 tests across 90 files pass; workers capped at two |
| Gate runner regressions | Seven pass |
| TypeScript / ESLint / formatting | Pass, including explicit prototype lint |
| Production build | Pass; proof URLs/assets remain absent from product output |
| Existing Phase 1/2 `--check` | Pass |
| Phase 3 proof `--check` | All 20 artifacts remain byte-identical |
| Broad source/composition matrix | 178 combinations / 5,696 frames pass |
| Chromium / WebKit Phase 4 suite | Seven checks pass per engine; sequential runs |
| Full pre-PR gate / physical iPhone | Not run |

The normal art test command now discovers both test modules, and the portable
pre-PR gate lints/formats all character tooling as well as the tests. Its existing
art/browser stages pick up the new regressions. The normal format check includes
the isolated prototype files. Hosted Actions/workflows remain untouched.

## Reproduce

From `frontend/`, set `POCKET_ART_PYTHON` to the existing Pillow 13.0.0 interpreter
and run `npm.cmd run test:art`. Tests need no raw archive. Use
`npm.cmd test -- --maxWorkers=2` for the front-end unit suite.

From the repository root, with the pinned free ZIP already present:

```powershell
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_wardrobe_proof.py --check
art/raw/.venv-art/Scripts/python.exe frontend/scripts/measure_wardrobe_proof.py
```

Measurements default to ignored `art/raw/issue-5-research/phase-4/`. To retain a
chosen run, explicitly pass `--output-dir docs/issue-5/phase-4`. Timings naturally
vary; source/recipe fingerprints identify the input. No raw source is committed.

The approved browser runs used the same sequential commands documented in
Phase 3, targeting `wardrobe.spec.ts`. Future service runs still require approval;
do not overlap engines or start a persistent preview. The eventual full pre-PR
gate remains required before any PR.

## Remaining checkpoint

- [x] Push the completed Phase 3 checkpoint on the existing branch.
- [x] Add meaningful generation/validation/alpha/provenance regressions.
- [x] Preserve generated proof images and current production assets.
- [x] Check a bounded matrix covering every source row and selected overlap risks.
- [x] Measure offline preparation and decoded source reuse with limitations stated.
- [x] Run approved temporary Chromium/WebKit checks and retain resource evidence.
- [x] Stop owned services and record browser results.
- [x] M4: user authorized Phase 5 after the technical/resource results.

Phase 5 records the recommended approach, supported options/limits, measured
costs, source permission, effort estimates and the proposed handoff to #6/#13.
Production scope and visual choices remain for review; persistence and artwork
adoption are not automatically implemented.
