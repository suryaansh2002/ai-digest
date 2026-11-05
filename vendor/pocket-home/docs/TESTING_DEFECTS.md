# Defects reproduced by the testing programme

The testing programme fixed all sixteen tracked defects in PR #20. Their regressions run as
ordinary assertions: no expected-failure markers remain in the frontend, backend
or browser suites. The user approved fixing the final nine defects on 2026-11-01,
on the same branch and PR #20. Physical-device and deployed-service checks remain
in [TESTING_DEVICE_CHECKLIST.md](TESTING_DEVICE_CHECKLIST.md).

| ID | Reproduction | Expected behavior | Test | Status |
| --- | --- | --- | --- | --- |
| REG-001 | A signed-in user's initial room fetch fails and there is no snapshot | Leave loading and expose a recoverable error | `frontend/tests/session.test.ts` | Fixed: `error` status, `LoadError` screen with Try again |
| REG-002 | A cached photo URL expires and storage refuses renewal | Exclude the expired URL from returned links | `frontend/tests/photo-workflows.test.ts` | Fixed: `signedUrls` returns only unexpired entries |
| REG-003 | Browser subscription exists, but registration with the server throws a network error | Clean up the browser subscription so notification status is accurate | `frontend/tests/push-subscription.test.ts` | Fixed: any registration failure unsubscribes and shows the friendly message |
| REG-004 | An authorized `INSERT` webhook contains a truthy non-object `record`, such as a list | Ignore the invalid record without a server error, consistent with the endpoint's containment contract | `backend/tests/test_notification_services.py` | Fixed: reject non-dictionary webhook records before field access |
| REG-005 | An owner deletes a successfully uploaded Storage object after a failed photo post; DELETE returns 200 but the file remains downloadable | Permit owner cleanup of their uploaded objects; keep outsiders denied | `backend/integration/test_storage.py` | Fixed: migration `0010` adds an owner-only DELETE policy (never for a file a post still uses) |
| REG-006 | A user creates a valid partner reaction, then PATCHes its `post_id` to their own post | Enforce the no-self-reactions rule on updates as well as inserts | `backend/integration/test_reactions.py`, `backend/supabase/tests/reactions_test.sql` | Fixed: migration `0010` adds the insert rule to the UPDATE policy's `with check` |
| REG-007 | Both partners insert their first photo while contending for the shared room row | Commit both posts and award the shared/weekly bonus exactly once; previously one request returned HTTP 500 / PostgreSQL `40P01` deadlock | `backend/integration/test_concurrency.py` (ordinary and seventh-day cases) | Fixed: migration `0010` locks the room row first in `quest_post_before` |
| REG-008 | Two reminder jobs both read an unclaimed room before either writes `last_reminder_date` | Send the user's daily reminder once; previously both jobs sent it | `backend/integration/test_reminders.py` | Fixed: the day is claimed with one conditional update before sending (`claim_reminder_day`) |
| REG-009 | Connection drops while already editing; Flip, Store and Place item remain clickable and issue PATCH requests | Disable mutation controls and retain local item state while offline | `frontend/tests/edit-overlay.test.tsx` (three cases) | Fixed: disable offline editing controls and guard item mutations at the data boundary |
| REG-010 | An offline user changes a pet's name and blurs the field | Prevent network-dependent renaming while offline | `frontend/tests/pets-components.test.tsx` | Fixed: disable offline renaming and guard blur/data updates against connection loss |
| REG-011 | A ready egg's Hatch button is clicked again before the first request finishes | Disable the pending action and submit one hatch request; server atomicity remains a separate protection | `frontend/tests/pets-components.test.tsx` | Fixed: per-egg pending lock, disabled busy action and retry after settlement |
| REG-012 | A thumbnail fails, then the card receives a renewed signed URL | Retry rendering with the renewed URL and leave the unavailable state | `frontend/tests/post-card.test.tsx` | Fixed: thumbnail failure belongs to its URL; renewed URLs render a fresh image |
| REG-013 | The guide parser receives Windows CRLF headings | Parse and return; previously it failed to advance and exhausted memory | `frontend/tests/markdown-newlines.test.ts` | Fixed: normalize CRLF/bare CR and advance on unrecognized pipe-prefixed text |
| REG-014 | A room's wallet changes while its WebSocket is disconnected, then the browser reconnects | Refresh the missed room row; previously coins remained stale until a separate session refresh | `frontend/e2e/room.spec.ts` | Fixed: refresh shared room fields on subscription/reconnect; ignore responses for a room already left |
| REG-015 | One partner feeds a pet using stored food; the database deletes the item and both see updated fullness, but the other partner retains the consumed food in inventory | Remove consumed items from both clients through realtime updates | `frontend/e2e/pets.spec.ts` | Fixed: reconcile inventory through an authenticated room read when a pet feeding update arrives |
| REG-016 | Mobile WebKit changes from portrait to landscape: the room container grows and the game loop advances, but the canvas retains its portrait dimensions | Resize the canvas to match its visible container in both orientations | `frontend/e2e/room.spec.ts` | Fixed: observe settled host dimensions, refresh Phaser bounds/scale and disconnect on destruction |

## Notes on the fixes

- **REG-007** lock order is now room row, then the per-person advisory lock, in every post. Posts for
  one house now queue on the room row; with two members that cost is negligible.
- **REG-008** claims before sending. If a job crashes after claiming and before sending, that day's
  reminder is lost instead of sent twice. For a daily nudge that is the better failure.
- **REG-005** deliberately refuses to delete an object that a post references, so a client can't break a
  live photo. Revisit it if a "delete post" feature is added.
- **REG-003** changed the error the user sees from the raw network error (for example "Failed to
  fetch") to the same friendly message used when the server refuses; the original error is kept as
  `cause`.
- Migration `0010` must be applied to a hosted database by hand, like the earlier migrations. The
  REG-008 fix is in the FastAPI package, so the deployed server needs the new code.

## Verification history

Each approved fix was preceded by an ordinary failing regression. On 2026-11-01,
removing the final markers reproduced seven frontend failures, one malformed
webhook failure and five browser failures (plus the passing Chromium resize
control). The fixes preserve those assertions as normal passing tests.

Additional checks cover offline data entry points, hatch retry after failure,
malformed record types, delayed room responses after sign-out/room changes, bare-CR
line endings and pipe-prefixed text. Guide component tests now read the actual
source without the temporary LF-normalizing mock. The bounded parser process stays
to contain any future non-terminating parser regression.

REG-005 through REG-008 were reproduced against disposable real Supabase services
with the unchanged migrations. The Storage tests verify persisted bytes, and the
reaction test verifies the saved `post_id`, rather than treating a successful
HTTP status as proof of authorization. The missing Storage DELETE policy is now
confirmed. Integration xfails accept only `KnownRegression`, raised for the
specific observed symptom, so setup errors remain failures.

The first Phase 3 Linux CI run exposed a scheduling race in REG-007's room-lock
barrier: both cases unexpectedly passed. The corrected test installs a temporary
test-only trigger between the foreign-key check and the unchanged reward trigger.
An advisory gate releases both HTTP requests only after they hold their FK locks.
The gate is removed after each case. It keeps the REG-007 regression deterministic, and the
test passes now that migration `0010` fixes the defect.
All four GitHub CI jobs passed after the synchronization correction in `70d61ea`.

REG-009 through REG-013 were first reproduced in Phase 4. Their former expected
failures now pass normally. Offline controls and the data layer both reject
mutations, thumbnail failures are keyed by URL, hatches track pending eggs and
release their locks in `finally`, and the guide parser normalizes line endings
and always consumes unrecognized text.

REG-014 and REG-015 were reproduced against real disposable Supabase Realtime.
Reconnect now reloads shared room fields in addition to inventory, photos and
pets. The shared room refresh ignores delayed responses after the user leaves.
Feeding emits a room-filtered pet update, which now reconciles inventory through
the existing RLS-protected read when `last_fed_at` changes. This avoids relying on
a key-only item DELETE matching `room_id`, and leaves subscription/RLS boundaries
unchanged. No new SQL migration is needed for these frontend fixes.

REG-016 first failed in Linux CI, then locally without a marker. Read-only
diagnostics confirmed a focused/visible page, advancing frames and an updated
container/scale parent size with stale canvas/game size. A `ResizeObserver` now
measures the settled host, refreshes Phaser's parent bounds before refreshing
scale, and disconnects during game destruction. The ordinary browser regression
checks portrait resize, landscape resize, return to portrait and pointer-to-world
movement after rotation in both engines. Physical iPhone rotation remains an
unperformed device check.

Concurrent joins, purchases, daily photo limits, hatching and food consumption
passed in the real integration suite. Production browser tests exercise actual
service-worker offline reloads, sign-out cleanup and update acceptance. Actual
iPhone photo orientation, installed PWA behavior, push delivery and OS suspension
remain in [TESTING_DEVICE_CHECKLIST.md](TESTING_DEVICE_CHECKLIST.md).

The final nine fixes require updated frontend and FastAPI deployments to take
effect in a hosted installation. Migration `0010` remains required for the earlier
database fixes. No hosted database or deployed application was changed by the test
or fix implementation work.

## Follow-up: pet Play/throw (#60, 2026-11-05)

The confirmed defect is a pending throw surviving a room switch and consuming
the first movement tap in the new room. Related regressions cover Edit and
removed-pet state leaks, floating hearts crossing rooms or accumulating under
repeated pats, blocked/unreachable ball targets, and a moving pet losing its pat
animation on the next frame. Local fixes and unit tests
are implemented on `bugfix/60-pet-play-movement`; native-touch browser acceptance
and the physical iPhone limitation are tracked in
[the issue notes](ISSUE_60_PET_PLAY_MOVEMENT.md).

The maintained tests are `frontend/tests/pet-interactions.test.tsx`,
`frontend/tests/pets-layer.test.ts`, `frontend/tests/pets.test.ts` and
`frontend/e2e/pet-touch-movement.spec.ts`. The original report of a persistent
physical iPhone freeze remains unconfirmed; this record does not claim that
broader symptom has been resolved or deployed.

## Follow-up: W, A, S and D lost in text fields (#64, 2026-11-05)

While the room screen was mounted, the scene registered W, A, S, D and the arrow keys with Phaser's keyboard
capture, which calls `preventDefault` on them for the whole page, so those letters never reached a text field
(they were also read as walking while typing). The fix registers the keys without capture
(`addKeys(..., false)`) and ignores walking keys while an input, slider, menu or editable area has focus
(`src/lib/typing.ts`).

Reproduced with a fake key press on the Room tab: all six probed keys were cancelled on the Room tab and none on
the Quests or Feed tab. The photo caption itself could **not** be made to lose letters in desktop Chromium or
WebKit after visiting the room, so the original report on a phone is not independently reproduced; the fix
removes the mechanism wherever it applies. Maintained tests: `frontend/tests/typing.dom.test.ts` and
`frontend/e2e/typing-keys.spec.ts`.
