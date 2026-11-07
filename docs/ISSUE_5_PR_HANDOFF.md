# Issue #5: research PR handoff

Branch: `feature/5-wardrobe-sprite-research` → `main`.

The user requested the single research PR and approved the full local pre-PR
verification on 2026-11-05. This document records the review package before that
gate. The exact tested commit, final results, service cleanup and PR URL belong
in the ignored gate receipt and PR description, so publishing those results does
not change the commit that passed verification.

## What the reviewer is receiving

The recommendation is to use Ordinary Bumblebee's verified free CC0 layers for
skin, hair, eye colour and independent clothing choices, while keeping existing
characters. The pack has one body shape; detailed body/face sliders stay in #63.
The proposed production home is #13, with shared Person/Clothes UI, preparation,
save, partner and offline support. Production implementation needs its own plan
and visual decisions; this PR supplies the evidence and handoff. Verification
also exposed a pre-existing pet reaction bug; the user separately approved its
minimal fix and deterministic regression. Main subsequently included the same
fix/regression through PR #62. This branch merges main `11dba6f` and keeps that
upstream implementation, without a duplicate production pet patch.

Start with the [final recommendation](ISSUE_5_PHASE_5_RECOMMENDATION.md), then:

| Review topic | Evidence |
| --- | --- |
| Existing characters and compatibility points | [Phase 1 baseline](ISSUE_5_PHASE_1_BASELINE.md) |
| Alternatives, licences and free-tier gaps | [Source shortlist](ISSUE_5_PHASE_2_SCOUTING.md) |
| Exact CC0 archive, layer inventory and missing controls | [Bumblebee audit](ISSUE_5_PHASE_2_BUMBLEBEE.md) |
| Person/outfit independence and game-scale fit | [Phase 3 proofs](ISSUE_5_PHASE_3_PROOFS.md) |
| Unit regressions, broader matrix and resource lifetime | [Phase 4 verification](ISSUE_5_PHASE_4_VERIFICATION.md) |
| Proposed architecture, milestones and estimates | [Phase 5 recommendation](ISSUE_5_PHASE_5_RECOMMENDATION.md) |
| Source permission and adoption boundary | [Asset register](ASSETS.md) |

Quick visual review: [eight looks](issue-5/proofs/looks.png),
[legacy comparison](issue-5/proofs/legacy-comparison.png),
[animated directions](issue-5/proofs/motion.gif).

## Code and test boundaries

- Proof code lives under `frontend/art/wardrobe-spike/` and the standalone art
  test entry. It does not register a production character or change profiles,
  live presence, PWA snapshots, room movement or the production picker.
- Python audit/build/measurement tooling pins provenance and reproduces review
  images. Raw downloaded packs stay ignored. The embedded notice is preserved
  byte-for-byte through a path-specific Git attribute.
- There are 26 new art regressions plus seven standalone browser checks per
  engine. Normal art test discovery includes the wardrobe tests; local gate
  formatting/linting includes the new tooling and prototype.
- Character assets/IDs, profiles, database migrations, dependency versions and
  hosted workflows stay unchanged relative to current main. The approved pet
  reaction fix is inherited from merged PR #62; the research PR adds no separate
  production simulation change.

## Test synchronization found during the first full gate

The initial full run on `540fa16` passed all non-browser stages and Chromium,
then stopped with two failures among 46 existing WebKit app journeys:

- The saved-sofa offline journey passed its functional assertions but WebKit
  emitted access-control errors for four local metadata reads during the network
  cut. The dedicated cached-asset journey now unloads the live document first,
  then opens the saved application offline. Other offline journeys still cover
  losing transport and reloading while the app is open. Saved pose/assets,
  read-only controls, zero writes and the strict page-error check remain asserted.
- The pet journey observed the shared loved state but missed the brief play pose
  with its 25 ms timer sampler. The observer now samples the scene after each
  update, when the displayed pose is known, and detaches on replacement/shutdown.
  It still requires both players to see the reaction, ball and play state.

These are two test-only synchronization changes, not changes to production pet,
room or offline logic. No skip, test retry, timeout increase or error filter
is added. The failing receipts/diagnostics remain ignored local evidence; the
final gate must pass on the new clean commit before the PR can open.

The two affected files then passed eight targeted WebKit checks: all four
journeys repeated twice, sequentially. Fixture accounts/data and the disposable
stack were cleaned afterward. The final full gate is still required; the
targeted pass is not a substitute for it.

A subsequent full run on `1d6a1a2` stopped before a populated-upgrade test could
start: Docker could not bind an allocated host port because it was already in
use. The fixture probes free ports but must release them before Docker starts,
leaving a startup race. A small wrapper now retries only that specific Supabase
startup error, with fresh owned projects/ports, after failed-start cleanup. It
stops after three attempts. Test bodies, assertions, teardown failures and all
other startup errors are never retried. Ten unit checks, needing no Docker or
optional integration dependencies, verify those boundaries. The populated-house
upgrade journey also passed afterward and its disposable stack stopped.
Production backend/database code is unchanged.

The full run on `1be3152` passed the earlier failure paths but exposed another
input assumption in the existing ball journey: a walkable grid tile can be
covered by the pet bar. The recorded click was at `(280.3125, 465.234375)` on
the small phone layout, near the bar's Cancel control; the prompt closed without
an observed ball. Target selection now rejects points covered by DOM controls,
and an explicit native hit-target assertion requires canvas before the click.
The test still requires the ball and catch reactions on both phones; no forced
click, test retry or product input change is used.

Further repeated pet checks exposed a real pre-existing simulation defect, not
just test timing: `PetsLayer.react()` sets a play timer on a moving pet, but
`stepPet()` handles its existing path first and immediately clears that timer.
A deterministic unit regression now reproduces the missing pause/reaction while
retaining the route for resumption. The user approved the minimal application
fix: give the play timer priority over walking, after the existing blocked-tile
recovery. All 21 pet unit tests, including the regression that failed before the
fix, now pass. TypeScript, lint and formatting pass too. The route is retained,
ball chasing still explicitly cancels the play timer, and character movement is
untouched. No failing-test marker or skip is added.

All nine targeted pet journeys then passed (three cases repeated three times).
Before the final gate, main advanced to `11dba6f`, merging #62 and the same
simulation correction with its regression. The merge retains upstream's
implementation and unit test rather than duplicating either, preserves its new
catch-sparkle assertions and adds our frame observer/visible-canvas input guard.
The final gate must run on this combined, clean commit; earlier counts describe
their own historical baselines.

The first full run after merging main (`6677fd3`) completed the feeding journey
but hit `ECONNRESET` on its fixture-cleanup DELETE. The test-only control API now
records successful cleanup of its own scope IDs and serializes deletion, so a
lost response can be replayed without duplicate database work. Unknown IDs still
return 404, wrong/missing authorization still returns 401, and failed cleanup is
not marked complete. Two unit regressions cover these rules. Only that DELETE
uses Playwright's `maxRetries: 2`, which retries connection resets, not HTTP
status codes or tests. The cleanup-success assertion remains mandatory.
The combined cleanup/startup unit selection passed 25 checks, and four real
feeding journeys (full/reduced motion, twice each) passed with fixture cleanup.

## Local verification before opening the PR

On a clean committed tree, with the approved temporary services:

```powershell
backend/.venv/Scripts/python.exe scripts/pre_pr.py
```

Use the pinned Node version and existing art Python environment. The full gate
includes frontend formatting/lint/type checks, catalogue/audio checks, frontend
and backend coverage, build, Python style, art tests, SQL suites, fresh/populated
database upgrades and Chromium/WebKit app/art/audio suites. Engines and database
stacks run sequentially; frontend test workers are capped at two. `--fast` does
not qualify for the PR. Keep all existing tests and platform-limit annotations.

Also run the baseline, chosen-source audit and proof builders in `--check` mode;
confirm no research URLs/assets appear in the production output. Review the
branch diff for unexpected product, migration, secret or workflow changes. All
owned temporary services must stop afterward; no interactive preview is needed.
Hosted Actions stays disabled.

The ignored receipt is `frontend/test-results/pre-pr/<commit>-<time>/report.json`.
Require `full: true`, `passed: true`, matching HEAD and a clean tree before push
and PR creation. Put actual counts and the Windows WebKit audio limitation in
the PR body; do not present an expected platform limitation as successful PCM
playback or physical-device acceptance.

## Decisions left for production planning

- Accept native 32x32 style/size, four-frame cadence and the proposed higher name
  label. The user selected the source and authorized this research handoff;
  no physical iPhone or final visual-setting acceptance is inferred.
- Review the proposed #13 scope, legacy same-key update policy, starting cache
  limits and stable catalogue IDs before production implementation.
- Review source hair-row-6 geometry and quarantine it until accepted; optional
  action gaps and absent sit/sleep/pat/throw poses stay with #21/#61.
- Measure a future browser compositor and production cache on real devices.
  Python timings and a preloaded eight-look Canvas proof are not those results.

This research PR can be reviewed on its recommendation, licensed proof and
regression evidence. Those later implementation decisions are not shipped
features promised by merging #5.
