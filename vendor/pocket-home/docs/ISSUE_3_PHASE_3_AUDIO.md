# Issue #3 — Phase 3: shared audio foundation

Date: 2026-11-04. Branch: `feature/3-furniture-rotation`.

**M3 complete locally.** Chromium native-audio checks pass; the installed Windows
WebKit has no Web Audio APIs, so its four PCM cases are explicitly skipped.
Unavailable-audio settings checks pass there. Phase 4 has not started.

## The simple version

Every sound now goes through one small mixer. Muting or leaving the app stops
its notes immediately. Missing audio cannot interrupt a purchase, save or game.
Skipped sounds are dropped, so returning to the app does not play a backlog.

```mermaid
flowchart LR
    Action["Local action"] --> Gate{"Sound on, volume above zero, foreground and unlocked?"}
    Gate -->|No| Skip["Stay quiet; keep the game working"]
    Gate -->|Yes| Policy["Check scope, duplicate ID, cooldown and budget"]
    Policy --> Clip{"Reviewed clip ready?"}
    Clip -->|Yes| Buffer["Play cached WAV"]
    Clip -->|No| Synth["Play short oscillator fallback now"]
    Synth --> Prepare["Prepare WAV for a future action"]
    Buffer --> Mixer["Shared volume and headroom"]
    Synth --> Mixer
```

## What changed

- `audioEngine.ts`: one context/master gain, foreground/gesture gates, bounded
  cue/voice policy, immediate cancellation, cleanup and scoped operation IDs.
- `audioBuffers.ts`: bounded lazy loading/decoding, request timeout, failure
  cooldown, LRU eviction and cancellation. No callback plays a newly loaded cue.
- `sound.ts`: existing `playSound` stays compatible; typed
  `playInteractionSound` accepts an operation ID, captured scope and an optional
  approved variant. Touchend/pointerup/click/keydown can unlock audio; pointerdown
  cannot. HMR/disposal removes listeners/subscriptions and closes the owned context.
- App/session/area/scene transitions reset transient ownership. Actual RoomView
  destruction also resets it, including a loading/retry transition with the same
  household. Captured pre-transition operation tokens are rejected afterward.
- Settings adds an accessible volume range, explicit preview and optional
  Footsteps preference. The old 50 ms preview timer is removed. Changes are local
  and remain usable offline or when storage/audio APIs are unavailable.
- Existing sound recipes, including main's purr/toss, remain oscillator fallbacks.
  Existing call sites use reviewed distinct WAVs when loaded. New gameplay
  callers, the wallet/result ownership audit and movement footsteps remain Phases
  4–5; this phase does not claim those paths are wired or all reward duplication
  has been removed.

```mermaid
sequenceDiagram
    participant UI as Action controller
    participant Engine
    UI->>Engine: Capture current scope before an async action
    Note over Engine: House, room or scene changes
    Engine->>Engine: Stop notes; invalidate scope; clear duplicate IDs
    UI->>Engine: Late result with old scope
    Engine-->>UI: Skip quietly
```

Phase 5 must pass captured scopes/operation IDs from the initiating action. An
engine boundary alone cannot identify stale callbacks in unchanged legacy code.

## Defaults and resource limits

| Setting / limit | Behaviour |
| --- | --- |
| Sound Effects | Existing saved choice preserved; missing choice defaults on |
| Effects volume | 30% initial app value; finite 0–100% range, remembered while muted |
| Footsteps | Off by default; subordinate to sound/volume; movement wiring is Phase 4 |
| Audible cues / voices | At most two cues and eight scheduled/active voices; one separate silent unlock primer |
| Priority | Important feedback can replace quieter cues; quiet feedback cannot evict a result |
| Cooldowns | Quiet 80 ms, normal/important 60 ms, footsteps 140 ms |
| Duplicate IDs | At most 128, expiring after 10 seconds; IDs represent operations, not furniture IDs |
| Loading | At most two requests/decodes; 3-second network timeout; failures back off 60 seconds |
| Files / decoded cache | 100 KB per WAV, mono, at most two seconds; 2 MiB decoded LRU budget |
| Gain/headroom | Volume × 0.65; decoded resampling peaks above 0.72 are normalized back down |
| Preparation | Eligible unlock prepares only pop/place; other clips load on demand |

The 30% app default is separate from the review page's 35% audition level. Actual
device balance remains a listening checkpoint. Muting/zero volume/backgrounding
does not create/resume a context or start new loads. Cancellation clears timeout
handles and aborts fetches. A native decode cannot be aborted, so its slot stays
occupied until it settles; repeated mute/unmute cannot accumulate decoders.
Decoded cache bytes already held may remain for reuse until eviction/disposal.

The foreground gate requires another eligible gesture even if browser suspension
finishes late. A delayed resume cannot unlock muted/backgrounded audio. Leaving
a scope cancels transient work while preserving reusable context/cache resources.

## Selected audio and offline preparation

35 original cues total **520,928 bytes**; see the
[asset notice](../frontend/public/assets/audio/NOTICE.txt) and
[measured manifest](../frontend/public/assets/audio/manifest.json).
They reproduce from the reviewed procedural recipes using `npm run audio:sync`.
`npm run audio:check` verifies exact bytes, hashes, levels and selection; CI runs it.
No dependency or third-party audio licence is added. The 90-choice review library
is not bundled. The production build precaches all 35 WAVs and their notice.

## Verification

| Check | Actual result |
| --- | --- |
| Full frontend suite, two workers | 786 passed / 84 files |
| Static and style | ESLint, TypeScript (through the production build), Prettier and diff whitespace checks passed |
| Generated assets | All 35 WAVs / manifest reproduced exactly; 163 catalogue rows and guide price tables remain consistent |
| Production/PWA build | Passed; all 35 WAVs present in the precache, full audition library excluded |
| Chromium 156.0.8078.4 | Six passed: capabilities, 70 decodes across 44.1/48 kHz, real mixer, corrupt-file fallback and settings |
| Windows WebKit 27.2 | Two passed (capabilities/settings), four PCM cases skipped because both standard/legacy Web Audio APIs are absent |
| Database/backend | Unchanged this phase; no database service or new backend test run |

The build retains its existing large-chunk advisory. Ignored local evidence is
`frontend/test-results/issue3-phase3-final.log` and the per-browser logs/copied
JSON reports. The tracked [native result summary](issue-3/audio-engine-browser.json)
records actual versions, capabilities, case outcomes and measured output.
Raw decoded peaks reach 0.7475 after resampling, explaining why the runtime
restores the 0.72 mix ceiling. All 35 clips have decoded RMS above 0.116 at both
rates. Measured placement output scales by 0.3 at the default volume; two
simultaneous placement clips at full volume peak at 0.556, without clipping.
Native endings release all cue voices. These are signal measurements, not a
physical listening claim.

Coverage includes muted/zero/hidden initialization, gesture retry, rejected and
late resumes, interruption, scope cancellation, partial construction/scheduling
failures, active and scheduled node cleanup, cue/voice priority, cooldown/dedupe
expiry/bounds, missing/invalid/oversize/stereo/silent/nonfinite audio, resampling
headroom, cache eviction, cancellation/timeouts, old preferences, storage refusal,
accessible controls and exact source-to-WAV reproduction.

Native checks ran with explicit user approval, one browser/server at a time:
`npm run test:audio:browser -- --project=chromium` and `--project=webkit`.
One loopback Vite server owns the standalone
`audio-e2e/` fixture; it reads no dotenv files and imports no app/backend entry.
Both real-time AudioContext constructors are disabled before module evaluation,
so output is rendered only with OfflineAudioContext, never to speakers. Checks
cover all 35 assets at 44.1/48 kHz, the real mixer with buffer/synth paths, overlap,
volume scaling, natural cleanup, corrupt-file fallback and settings reloads.
The offline engine fixture shims lifecycle state/resume only; it does not prove
real iPhone unlock/interruption behaviour.

The first WebKit run exposed the absent native renderer. A capability snapshot
now records all four constructors before the fixture disables real-time output.
Only an actually absent renderer in Windows WebKit permits the four PCM skips;
missing APIs in Chromium or non-Windows CI fail the tests. Skips are not passes.
The CI WebKit job must exercise native PCM on a supported runtime; its result is
not claimed locally. Actual iPhone/PWA/listening checks remain Phase 6.

Both successful and failed runs stopped their owned browser/server. Cleanup was
verified: no audio-config Node processes or listener on loopback port 4181 remain.
No Docker/Supabase/FastAPI or interactive app preview was started. No speaker
output, physical listening outcome or silent-switch guarantee is claimed.

## Next checkpoint

Review the completed local M3 checkpoint before Phase 4: real furniture facings, shared rotated geometry and
optional local-distance footsteps. Phase 5 adds Rotate controls, save/sync and
semantic action callers. No database or hosted changes were needed in Phase 3.

API references checked during implementation:
[decodeAudioData and device-rate resampling](https://developer.mozilla.org/en-US/docs/Web/API/BaseAudioContext/decodeAudioData),
[gesture-sensitive resume](https://developer.mozilla.org/en-US/docs/Web/API/AudioContext/resume),
[ended-node cleanup](https://developer.mozilla.org/en-US/docs/Web/API/AudioScheduledSourceNode/ended_event).
