# Character/wardrobe proof — issue #5

Review-only code and generated samples. The app entry, production character
registry, shipped assets and database do not import these files.

`looks.json` selects actual Phase 2 source rows, keeping person and outfit choices
separate. `../../scripts/build_wardrobe_proof.py` validates the pinned free ZIP and
prepares `generated/` plus the offline images in `docs/issue-5/proofs/`.
Use the existing Pillow 13.0.0 art environment; add `--check` for byte comparison.

`index.html` / `proof.ts` use the standalone art Vite config (`envDir: false`,
no PWA plugin/backend). The production Avatar displays the legacy reference;
a separate native 32x32/four-frame adapter displays the new samples. Furniture
and room tiles use the existing renderers/helpers. Prepared textures are reused,
not recomposed on animation frames. Eight samples are a bounded review set, not
a production caching implementation or catalogue.

Phase 3 temporary browser verification finished and its services stopped.
Phase 4 adds a paused-frame selector and read-only resource metrics. Its approved
checks passed seven tests per engine, Chromium then WebKit, and owned services
stopped. No persistent preview is running. Ask before future temporary services.
Use `npm run test:art:browser -- wardrobe.spec.ts --project chromium --workers 1`,
then `--project webkit`, sequentially. Do not start a persistent preview without
permission. The test runner stops its own server.

Ordinary Bumblebee art: CC0; original notice and archive fingerprints are under
`docs/issue-5/bumblebee/`. Room/reference art retains the existing private-project
licences in `docs/ASSETS.md`. Do not republish this combined proof as an asset pack.
The full source ZIP remains ignored under `art/raw/issue-5-research/`.

See [Phase 3 evidence](../../../docs/ISSUE_5_PHASE_3_PROOFS.md) for artifacts,
known limits, and [Phase 4 evidence](../../../docs/ISSUE_5_PHASE_4_VERIFICATION.md)
for strict recipe/crop/alpha regressions, coverage and resource-check status.
The normal `test:art` command includes the wardrobe tests without raw downloads.

[Phase 5 recommendation](../../../docs/ISSUE_5_PHASE_5_RECOMMENDATION.md) records
the proposed production handoff. This proof preloads eight prepared looks; its
measurements do not establish browser composition speed or a production LRU cache.
