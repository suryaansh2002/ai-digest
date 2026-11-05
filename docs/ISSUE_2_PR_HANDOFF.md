# Issue #2: PR and release handoff

PR: [#49](https://github.com/suryaansh2002/pocket-home/pull/49). Branch: `feature/2-room-art`, targeting `main`.
PR creation was authorized on 2026-11-03. All work remains on this one branch and in one issue PR.

## Latest-main integration

Integrated main `841f014` before opening the PR. Resolved the npm-script conflict
by keeping both the economy command and the artwork/catalogue commands. All 50
original catalogue definitions/prices remain unchanged.

Main's merged economy guardrail requires rugs and wall decor to cost at least
25 coins. Ten new proposals needed adjustment; the existing bands were retained:

| New item key | Proposed coins | Final coins |
| --- | ---: | ---: |
| `bathroom_mat` | 20 | 25 |
| `bathroom_mat_small_mint` | 15 | 25 |
| `bathroom_mat_small_blue` | 15 | 25 |
| `bathroom_mat_large_blue` | 20 | 25 |
| `bathroom_mat_large_sage` | 20 | 25 |
| `bathroom_mat_contour_mint` | 18 | 25 |
| `bathroom_towel_rail` | 20 | 25 |
| `clock_study_wall` | 20 | 25 |
| `study_wall_notes` | 15 | 25 |
| `mirror_square` | 20 | 25 |

Generated SQL and guide tables were regenerated. The economy model remains
inside its guardrails: an average item rounds to 57 coins; the modeled house
takes 43/82/154 days for devoted/typical/casual play with the existing assumptions.
Historical Phase 1 proposals are preserved as research, not a live price list.

## Evidence boundaries

- After latest-main integration: **574 frontend tests / 67 files**, lint,
  formatting, catalogue drift check, typecheck and production/PWA build pass.
- Before integration, at Phase 4 commit `87cd6ee`: eight exporter tests, seven SQL
  suites, 20 distinct app checks across regression/targeted runs and four renderer
  checks passed. [Phase 4 evidence](ISSUE_2_PHASE_4_ACCEPTANCE.md) records the
  screenshots, original harness failures and corrections.
- The screenshots show the art accurately but were captured before the ten price
  adjustments/latest room-control UI. For current prices use `catalog.ts` and the
  generated guide. The production offline test calculates its expected balance
  from that catalogue (now 190 rather than the historical screenshot's 195).
- CI must re-run the complete integrated branch. Its outcome, review approval,
  merge and physical-phone results are pending until observed. No local test
  services were started for PR preparation.

## Review and release gates

1. Review all 113 selections, provenance/permissions, footprint corrections and
   final prices. Raw packs remain ignored; only permitted processed artwork and
   notices are committed. Reproduction: [art instructions](../frontend/art/README.md).
2. Require the frontend, backend, database, integration and Chromium/WebKit CI
   jobs to pass on the actual PR head. Keep the original catalogue and house
   rules intact. Physical iPhone checks remain in the Phase 4 checklist.
3. Before applying the catalogue seed to hosted Supabase, verify both intended
   clients/PWAs have the compatible frontend. Older clients ignore unknown item
   keys in their icon, furniture and collision lookup; a waiting update prompt
   alone does not prove that both devices have updated. A mixed-version/new-item
   acceptance check remains a release gate, not a claimed passing test here.
4. Promote the compatible frontend first while new catalogue keys are absent or
   held unavailable on the server. Verify the new shop and atlas on both devices,
   the actual deployed commit, and offline refresh/update behaviour. Do not expose
   purchases while an older active client could render new furniture invisibly.
5. Only after explicit hosted-operation authorization and those checks, apply
   `backend/supabase/seed_catalog.sql` in one transaction through the established
   deployment process. This issue adds no schema migration; the target schema
   must already match the reviewed main baseline. Review the exact 163-row seed
   diff before running it; never treat generation as application.
6. Smoke-test a new purchase, coin debit, placement in another room, partner sync,
   reload and offline drawing. Record actual build/device/SQL outcomes. To stop
   new sales, disable exactly the 113 new keys on the server using reviewed
   operator SQL; retain purchased rows, keys, prices and compatible assets. Do
   not recover by deleting inventory or promoting a client that cannot draw it.

The PR does not authorize deployment, hosted SQL, merge or reviewer approval.
Per-room saved themes remain #7; furniture interactions and additional properties
remain separate issues. Phase 5 is in progress until its review/release outcomes
are actually recorded.
