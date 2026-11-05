# Physical-device release checks

Issue #2's additional furniture/touch, room-edge and offline review is tracked
in [Phase 4 acceptance](ISSUE_2_PHASE_4_ACCEPTANCE.md#physical-iphone-review-manual).
Those physical checks remain unperformed; automated screenshots are linked
separately from their manual results.

Run these on both intended iPhones against the release candidate, using dedicated
test accounts and photos. Chromium and Playwright WebKit cannot establish these
OS-level behaviors. Record the build, iOS versions, device models, date and results
in the release review. These checks have not been performed by the automated suite.

| Check | Result / evidence |
| --- | --- |
| Install from Safari using Add to Home Screen; launch standalone and sign in/pair | Not run |
| Open camera and library; post portrait, landscape and HEIC photos; verify orientation, compression and partner visibility | Not run |
| Rotate both devices (review REG-016); check canvas sizing, safe areas, keyboard and touch drag/collision controls | Not run |
| Walk, tap a pet, change tabs and close one app; verify partner presence and pet simulation handover | Not run |
| Background for 30 seconds, then longer OS suspension; foreground and verify movement, wallet, inventory and photos recover | Not run |
| Open a saved room in airplane mode from Home Screen; verify disabled network actions, then reconnect | Not run |
| Sign out while online; cold-open offline and verify the previous room/photos are absent | Not run |
| Publish a new build; accept the update prompt and verify the new version without losing the session | Not run |
| Enable notifications in the installed app; verify permission, delivery to the other phone and photo deep link | Not run |
| While foregrounded, verify in-app feedback; disable notifications and verify delivery stops | Not run |
| Verify deployed webhook/cron wiring and the reminder's room-timezone/day behavior | Not run |
| Verify core posting/gameplay still works while the extras server is unavailable | Not run |

For notification checks, use the configured release/staging VAPID and webhook
settings; automated test runners intentionally do not send device notifications.
Apply and rehearse pending database migrations before checking a deployed build.

Review [TESTING_DEFECTS.md](TESTING_DEFECTS.md) and confirm the release candidate
contains its fixes before accepting a release. All tracked fixes have automated
regressions; the physical-device checks above remain unperformed until recorded.
Detailed feature walkthroughs remain in [TESTING.md](TESTING.md).
