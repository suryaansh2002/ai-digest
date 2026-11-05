# Issue #3 — Phase 6: regression and listening acceptance

Date: 2026-11-04. Branch: `feature/3-furniture-rotation`.
Phase 5 `0262334` is pushed. Main `8890368` is integrated as `8a0f565`.
The user approved sequential temporary verification services; interactive preview
and hosted rollout remain off.

## Acceptance design

```mermaid
flowchart LR
    Code["One committed branch"] --> Gate["Full local test gate"]
    Gate --> Data["Fresh SQL + real upgrade rehearsals"]
    Data --> Browsers["Chromium, then WebKit"]
    Browsers --> Proof["App journeys + artwork + native audio capability"]
    Proof --> Review["One PR with exact commit and results"]
    Review --> Human["Physical phone and listening checklist"]
    Human --> Release["Separate release authorization"]
```

Automated acceptance covers all existing suites, not just the two new furniture
journeys. The new `furniture-save-loss.spec.ts` also commits a real rotation in
Postgres, replaces its acknowledgement with an HTTP failure, and checks that
the app rereads the saved pose without a second write/turn, extra coin spend or
reload reset. Existing tests cover stale versions, draft cancellation, paused
rollout, geometry, quiet remote/wallet updates and the actual old PWA bundle.

## Reproducible local gate

Hosted CI remains disabled. Run the gate on a **clean committed tree**:

```sh
scripts/pre-pr.sh
```

On Windows PowerShell, the equivalent entry point avoids requiring WSL:

```powershell
backend\.venv\Scripts\python.exe scripts/pre_pr.py
```

The shell entry delegates to the same Python runner on every platform. Configure
the Node version from `frontend/package.json`, install backend test dependencies,
and use `POCKET_ART_PYTHON` for a separate pinned-Pillow art environment. The
runner uses an existing environment; it does not upgrade dependencies during a
verification run. `--list` prints the plan without starting test services.
`--fast` is explicitly insufficient for opening a PR.

The full gate includes format/lint/types, generated catalogue **and audio**,
frontend coverage with two workers, production/PWA build, backend lint/coverage,
nine exporter cases, every SQL suite, fresh integration and each frozen/populated
upgrade in its own process. Chromium and WebKit run sequentially, each with all
app journeys, art/movement fixtures and native audio fixtures. Fresh session
stacks cannot remain alive while an upgrade stack starts. Existing suite owners
stop their own services/projects; unrelated projects are never pruned.

Seven runner regressions verify complete suite selection, bounded unit workers,
serial browser engines and fresh/upgrade process separation, plus head/tree
changes during a run. A redirected Windows log regression verifies Unicode
failure output cannot mask the original suite failure. No workflow is enabled,
submitted or edited by this phase.

## Result records and checkpoints

The runner prints an exact Git SHA and writes an ignored receipt at
`frontend/test-results/pre-pr/<sha>-<timestamp>/report.json`, plus one log per
stage. A full acceptance receipt must have `full: true`, `passed: true` and the
PR head SHA. A partial or fast run never qualifies. The PR description is the
handoff record for the actual run's SHA, counts, failures fixed and device gaps;
this procedure does not substitute an earlier phase's results for that run.

- [x] Integrate main's local-only test policy while preserving issue #3 changes.
- [x] Make the full runner usable on Windows and Unix with bounded, serial jobs.
- [x] Preserve audio/generated-asset checks in the full local gate.
- [x] Add a real committed-save/lost-acknowledgement regression.
- [x] Add tests for full gate composition, non-overlapping upgrade projects and exact-head/tree stability.
- [x] Update the player guide for Rotate/drafts, conflict recovery and sound ownership.
- Gate execution and exact results: recorded by the receipt and PR description.
- [ ] Physical phone/listening checks below: not performed by browser automation.
- [ ] Other developer review and hosted release: separate checkpoints.

## Physical listening and touch acceptance

The previously approved palette is retained. Automated native PCM checks do not
establish what a physical speaker, silent switch or headphones sound like. The
installed Windows WebKit lacks standard/legacy Web Audio; its measured capability
skips remain explicit and cannot count as native PCM passes.

| Manual check | Status |
| --- | --- |
| iPhone Safari and installed PWA: portrait/landscape controls, safe areas, top-left rotation, non-square picking | Unperformed |
| Actual speakers/headphones: each furniture cue, pet family, game result/reward and volume balance | Unperformed |
| Mute, zero volume, silent switch, interrupted call, background/resume and fresh foreground gesture | Unperformed |
| Optional footsteps across a longer session; fatigue and simultaneous interaction mix | Unperformed |
| Offline PWA with audible adopted sample and muted/offline settings | Unperformed |

Until these outcomes are recorded, describe the checkpoint as automated
acceptance with manual device gaps. A review PR may remain draft; do not claim
production/device acceptance or enable house rotation from these results alone.

## Phase 7 handoff

Phase 6 is the last implementation/testing phase. Phase 7 is the single PR,
developer review and release handoff, not another feature branch. Migration 0021
is still available on the integrated main baseline. Apply migrations/catalogue
capabilities only under separate hosted authorization. The house flag defaults
off; enabling requires contract 2. After a nonzero pose exists, pause new turns
while preserving required contract 2 and existing directions. Never reopen
legacy direct-write grants or downgrade the client contract as recovery.

Core pose operations use Supabase independently of FastAPI extras. Cross-player
geometry races remain outside the database pose contract. Artwork, prices,
starters and house caps remain unchanged from the approved earlier checkpoints.


Full-suite corrections: the initial all-journey Chromium run passed 44 cases
and found two remaining historical assertions: the area test expected the
pre-0021 trigger error rather than the managed-grant 42501 denial, and the house
offline test still required v2 rather than v3. Both now assert the current
contract; the grant case additionally checks that the saved flip is unchanged.
No scenario is skipped or converted to expected failure. A Windows cp1252
exception while printing the failure log was fixed with explicit UTF-8 streams
and a regression test. The full gate must be rerun on the corrected committed
head; these preliminary passes are not a qualifying final receipt.
