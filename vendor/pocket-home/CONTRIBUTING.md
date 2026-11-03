# Contributing to Pocket Home

Two people build this repo in parallel: **Aishwarya** and **Suryaansh**. The work is split so each of us owns whole areas of the code and neither waits on the other except at the very end of a chain. This page says who owns what, in what order, and how we keep our changes from colliding.

Issue numbers below are GitHub issues in this repo. Every open issue is assigned to its owner and carries an `owner: aishwarya` or `owner: suryaansh` label.

## Who owns what

| # | About | Needs | Owner |
|---|---|---|---|
| 1 | House split into areas | none | Aishwarya |
| 2 | Free art for new rooms | none | Aishwarya |
| 3 | Furniture rotation | none | Aishwarya |
| 4 | Manual "thinking of you" nudge | none | Suryaansh |
| 5 | Wardrobe sprite research | none | Aishwarya |
| 6 | More character options | none | Aishwarya |
| 7 | Area switcher UI | #1 | Aishwarya |
| 8 | Async mini-game framework | none | Suryaansh |
| 9 | Garden outdoor area | #1, #7, #2 | Aishwarya |
| 10 | Multi-facing furniture art | #3 | Aishwarya |
| 11 | Richer pet interaction | none | Suryaansh |
| 12 | Automatic fun notifications (and hungry pets) | #4 | Suryaansh |
| 13 | Wardrobe UI and persistence | #5 | Aishwarya |
| 14 | Economy rebalance | #2, #8 | Suryaansh |
| 15 | Pets roam between areas | #1, #7, #9 | Aishwarya |
| 16 | New pet animations | #11 | Suryaansh |
| 17 | Memory match game | #8 | Suryaansh |
| 18 | Tic-tac-toe game | #8 | Suryaansh |
| 19 | Word guess game | #8 | Suryaansh |
| 21 | Sit and sleep framework | #3 | Aishwarya |
| 22 | Interactive objects (lamp, fireplace, TV, record player, piano) | #3, #2 | Aishwarya |
| 23 | Together moments and goodnight | #21, #4, #14 | Suryaansh |
| 24 | Pets and mini-games hooks | #21, #8, #11, #15, #16 | Suryaansh |

"Needs" lists hard dependencies: do not start the issue until those have merged.

**Aishwarya (12 issues).** The whole house and furniture engine, plus the art and character work.
Suggested order: #5 → #1 → #3 → #6 → #13 → #7 → #9 → #15 → #21 → #22, with the art issues #2 and #10 slotted in ahead of whatever needs their art. #13 comes before #21 so the sit and sleep poses account for the wardrobe approach.

**Suryaansh (11 issues).** Notifications, mini-games, pets, economy, and the late "together" features.
Suggested order: #4 → #12, then #8 → #17 → #18 → #19, then #11 → #16, then #14, then #23 and #24 once their prerequisites have merged.

### Why this split works in parallel

- Each owner has whole areas of the code. The house, furniture, rotation, interaction and character code belongs to Aishwarya. Notifications, mini-games, pet behaviour and pricing belong to Suryaansh.
- Dependencies flow one way. Aishwarya never waits on Suryaansh. Suryaansh waits on Aishwarya only at the tail: #14 needs #2, #23 needs #21, and #24 needs #21 and #15. By then those will have merged.
- If either of us needs relief, the tail of a chain can be handed over cleanly, for example #22 from Aishwarya's side.

## Working agreement

- **One branch and one pull request per issue.** Name the branch `feature/<issue number>-<short-name>` and write `Closes #<n>` in the description. Keep pull requests small.
- **Cross-review.** Each of us reviews the other's pull requests. A pull request merges once the other person has approved it and CI is green. Suryaansh keeps at most two pull requests open at a time so reviews stay manageable.
- **CI must pass.** The jobs are `frontend`, `backend`, `database`, `integration` and `browser` (Chromium and WebKit). The Vercel preview check can show a failure on pull requests from accounts that are not on the Vercel team; that is a permission message, not a build failure.
- **Run the checks locally first.** Commands and conventions are in [docs/TESTING.md](docs/TESTING.md). In short: `npm run lint`, `npm run typecheck`, `npm test` and `npm run build` in `frontend/`, `npm run test:db` for SQL changes, `pytest` and `ruff check .` in `backend/`, and `npm run e2e` for browser journeys (needs Docker, Playwright browsers and Python).
- **Add tests with every change.** If a change fixes a defect, add a regression test that fails without the fix.

### Definition of done (every issue)

- Lint, typecheck and tests pass, including `npm run test:db` and `pytest` when backend or SQL changed.
- Tests are added or updated (vitest, SQL tests in `backend/supabase/tests/`, Playwright where a UI flow changes).
- `docs/GUIDE.md` and `PROJECT_SPEC.md` match the new behaviour. Run `npm run catalog:sync` when the catalogue changes.
- New catalogue items are priced with the bands in `frontend/src/game/economy.ts` (see `docs/ECONOMY.md`); `npm test` fails if one is outside its band.
- Sound toggle and reduced-motion setting are respected, and it works on a phone (tap targets, iOS safe areas).
- Core features still work without the FastAPI server.

### Art

- **Free licences only.** Record the source, author and licence of every asset in [docs/ASSETS.md](docs/ASSETS.md). Generated or hand-made art is fine and is recorded the same way.
- **Art arrives as its own pull request**: the files, the `catalog.ts` entries and the `docs/ASSETS.md` row. Keep `catalog.ts` changes append-only so rebases stay trivial.
- Keep the pixel style and scale consistent with the existing room.

### Database migrations

- Migrations live in `backend/supabase/migrations/`, numbered in order. Put the number you are using in your pull request title.
- If two branches pick the same number, **whoever merges second renumbers while rebasing.** The database test runner picks migrations up automatically, so a renumber is safe.
- Migrations are applied to the hosted database by hand at deploy time, never from a pull request. Say so in the description so it is not forgotten.

### Files that attract merge conflicts

`frontend/src/game/catalog.ts` and the SQL it generates, the price tables in `docs/GUIDE.md`, `frontend/src/data/realtime.ts`, the Phaser scene files, and the migration numbers. Rebase on `main` before opening a pull request and again before merging.

## Deployment

- **Frontend:** Vercel deploys automatically when a pull request merges to `main`.
- **Backend (`backend/pocket_home`):** the FastAPI package is vendored into the `ai-digest` repo with `git subtree` and served at `/pocket`. After a merge that changes it, the vendored copy is updated there and deployed.
- **Database:** new migrations are applied to the hosted Supabase project by hand after the merge, before or together with the deploys above.
- Pull requests that need any of these say so in their description.

## More

- Project spec: [PROJECT_SPEC.md](PROJECT_SPEC.md)
- Setup, commands and deployment details: [README.md](README.md)
- Testing guide, defect register and device checklist: [docs/TESTING.md](docs/TESTING.md), [docs/TESTING_DEFECTS.md](docs/TESTING_DEFECTS.md), [docs/TESTING_DEVICE_CHECKLIST.md](docs/TESTING_DEVICE_CHECKLIST.md)
