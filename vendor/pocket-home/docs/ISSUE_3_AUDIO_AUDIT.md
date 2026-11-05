# Issue #3: interaction audio audit and proposed design

Current implementation: [Phase 5 ownership and results](ISSUE_3_PHASE_5_CONTROLS.md). The tables below retain the original planning audit; they are not claims that the completed callers remain unwired.

Audit date: 2026-11-03. Baseline: main `3507f11` on
`feature/3-furniture-rotation`.

The user added interaction audio to the same issue/branch. Sections below record
the original source-code audit and approved design, not a listening report.
The audit itself started no services or playback. Since design approval,
[Phase 1](ISSUE_3_PHASE_1_FOUNDATION.md) extracts the existing recipes unchanged,
adds candidate recipes/typed event definitions and an authorized local browser
audition page. Engine hardening/caller wiring remain future phases. See the
[main design and seven-phase tracker](ISSUE_3_FURNITURE_ROTATION_PLAN.md).
The user's 2026-11-04 feedback accepts the sofa artwork and requests more
distinct/audible sound choices. [Audio review 2](ISSUE_3_AUDIO_REVIEW_2.md) records
69 balanced WAV options and authorized muted-browser/decoded-output checks;
sound selection is still pending.

## Phase 3 implementation update (2026-11-04)

The user approved the next phase after M2. The shared engine, lifecycle/budget
policy, device volume/footsteps preferences and 35 original reviewed game WAVs
are now implemented. See [Phase 3 evidence](ISSUE_3_PHASE_3_AUDIO.md) for actual
results, service cleanup and the Windows WebKit native-audio gap. The sections below are
the historical baseline audit; new gameplay event ownership is still Phase 5.

## 1. What already makes sound

The app already uses Web Audio to synthesize seven short effects. There are no
audio files in this implementation. Several actions share the same effect.

| Existing effect | Current use | Source |
| --- | --- | --- |
| `coin` | Wallet increases, rewarded score rounds, every finished tic-tac-toe move, solved Word Guess | `src/ui/CoinCounter.tsx`, `src/features/games/{GamesSheet,TicTacToe,WordGuess}.tsx` |
| `buy` | Successful furniture/egg purchases | `src/features/shop/ShopPanel.tsx` |
| `place` | Successful inventory placement | `src/features/decorate/EditOverlay.tsx` |
| `pop` | Flip/store, reactions, feeding, nudges, accepted game moves, some round results, settings preview | Corresponding feature components |
| `post` | Successful photo post | `src/features/quests/QuestsPage.tsx` |
| `hatch` | Successful egg hatch | `src/features/pets/PetsPage.tsx` |
| `error` | Many failed purchases, saves and game requests | Corresponding feature components |

Paths in this audit are relative to `frontend/` unless stated otherwise.
The recipes, browser unlock handling and playback are in
[`sound.ts`](../frontend/src/lib/sound.ts). The per-device Sound Effects switch
is in [`settings.ts`](../frontend/src/lib/settings.ts) and
[`SettingsScreen.tsx`](../frontend/src/features/settings/SettingsScreen.tsx).
Existing users have sound **on by default**; preserve their saved choice.

There are already mocked Web Audio tests in
[`sound.dom.test.ts`](../frontend/tests/sound.dom.test.ts), plus a settings
browser test. These check API calls/settings, not what an iPhone actually hears.

## 2. Where useful feedback can be added

Use short, soft sounds that match the pixel-art home. A sound acknowledges an
action; a success sound must not claim an unsuccessful save or an unearned reward.

| Interaction | Current behaviour | Proposed feedback / timing | Phase |
| --- | --- | --- | --- |
| Select furniture or inventory item | Silent | Quiet selection tick when selection actually changes | 5 |
| Rotate a placement draft | Feature not implemented | Quiet preview tick after a valid draft change; no saved-success cue | 5 |
| Place, move, rotate, flip or store | Place/store have feedback; flip success only; drag move silent | Distinguishable soft cues after a confirmed save; one gentle rejection cue for an attempted invalid action | 5 |
| Drag preview / blocked tiles | Visual feedback | Keep continuous preview silent; no sound every pointer move or frame | 4-5 |
| Change rooms / enter or finish Edit / open inventory | Silent | Subtle transition cue only after an accepted state change | 5 |
| Walk around the room | Silent | Optional quiet footsteps based on actual local distance travelled; default off | 4 |
| Tap a pet / feed / hatch | Tap silent; feed uses pop; hatch has melody | Soft pet-panel cue, warmer feed cue; keep a short hatch celebration | 5 |
| Purchase / post a photo | Already have cues | Retain and balance existing cues; one confirmation per action | 5 |
| React / send a nudge | Pop; reactions are optimistic | Soft acknowledgement; a reaction tap is not proof of server persistence | 5 |
| Memory Match | Cards, matches and mismatches silent | Card flip, match and gentle mismatch cues for valid game transitions | 5 |
| Tic-tac-toe | Pop for a move; coin for every finished move | Move cue plus appropriate win/draw/loss result, with reward only if confirmed | 5 |
| Word Guess | Accepted submissions pop; solved final guess coin | Submission/invalid-word/result cues; keep individual letter typing quiet | 5 |
| Practice / queued results | Some paths silent | Neutral completion feedback; no coin promise and no later backlog of sounds | 5 |
| Sound setting | Pop after a 50 ms timer when enabled | Explicit enable/volume preview through the shared engine; no preview when disabling | 3 |

The current game registry contains exactly Memory Match, tic-tac-toe and Word
Guess; all three were inspected. Recheck the registry in Phase 1 if main has
changed, so newly added games receive the same action/result review.

This is an interaction pass. Background music, looping room ambience, autonomous
pet cries, and TV/piano/record-player playback are future work. Shared object
states remain issue #22; sit/sleep interactions remain #21. Sound hooks can be
reused by those features later.

## 3. Problems to address while adding cues

These are source observations. They have not been reproduced through listening
in this planning step.

1. **Potential duplicate rewards:** `CoinCounter` sounds on a balance increase,
   while game components also explicitly play `coin`. The same reward can reach
   both paths. Wallet refreshes/partner earnings can also cause a local chime.
2. **Misleading result cue:** tic-tac-toe chooses `coin` for any finished move,
   without distinguishing win, loss or draw at that call site. Word Guess also
   selects its coin cue from solving, rather than an explicit award check.
3. **Muted engine activity:** gesture handlers can create/resume an AudioContext
   while Sound Effects is off. Muting does not stop notes already scheduled.
4. **No common budget:** there is no master volume, voice cap, cooldown,
   duplicate-event policy or explicit ended-node cleanup. Adding frequent cues
   without those controls could create excessive overlapping sound/work.
5. **Lifecycle gaps:** there is no explicit hidden-page gate/stop policy, and
   oscillator/gain construction can throw outside the existing creation guard.
   Sound failures must never disrupt the game action that requested them.

## 4. One small shared sound system

Extend the existing engine rather than introducing a second Phaser sound engine,
an audio framework or a backend service. Existing synthesized effects remain
available. Following the revised audition, selected short WAV cues may use
cached decoded buffers in that same engine; credit/precache only the adopted
set. The full review library is not part of the production download.

```mermaid
flowchart TD
    Action["Accepted local action or confirmed save"] --> Event["Typed interaction event"]
    Event --> Policy["Sound on? Foreground? Duplicate? Priority?"]
    Policy -->|Allowed| Engine["One Web Audio engine + master volume"]
    Engine --> Cue["Short bounded sound"]
    Policy -->|Skip| Quiet["Game continues silently"]
    Remote["Partner update / reload / redraw"] --> Visual["Update visuals without replaying local cues"]
```

- Add a small typed `playInteractionSound(...)` boundary mapping semantic actions
  to recipes. Keep the existing low-level entry point during migration; move
  callers onto consistent timing/ownership, without a general event-bus rewrite.
- Give each logical local action **one sound owner**. Make the wallet counter
  visual-only; initiating action controllers own confirmations/results. A result
  with coins uses one combined result/reward cue, not two competing celebrations.
  Audit every coin-producing path before removing the global wallet cue.
- Where duplicate callbacks are possible, use a local operation ID and bounded,
  expiring in-memory deduplication. Do not dedupe by item ID: repeated deliberate
  rotations are separate actions. No database event log or network audio messages.
- Add a master gain, bounded active/scheduled voices and short cooldowns.
  Important result/error feedback takes priority over footsteps/selection ticks.
  Decide exact gains and limits during the Phase 1 sound review.
- Stop scheduled/active notes when muted or backgrounded; disconnect ended nodes.
  Drop skipped cues, rather than playing a backlog after reconnect/unlock.
  Clear transient audio ownership on logout/house/scene changes.
- Respect browser gesture requirements. Do not initialize/resume while muted;
  recover from suspension/interruption on an eligible foreground gesture. Catch
  creation/resume/scheduling failures; unsupported audio leaves gameplay usable.
- Keep audio and reduced-motion settings independent. Keep visible feedback;
  sound must never be the only explanation of success, rejection or game outcome.

### A preview and a successful save mean different things

```mermaid
sequenceDiagram
    participant Player
    participant Game
    participant DB as Existing save API
    participant Audio
    Player->>Game: Rotate placement draft
    Game->>Audio: Quiet preview tick, if valid
    Player->>Game: Place
    Game->>DB: Save full item pose
    alt Save confirmed and action still current
        DB-->>Game: Saved
        Game->>Audio: One placement confirmation
    else Rejected / failed
        DB-->>Game: Failure
        Game->>Audio: One gentle failure cue + visible explanation
    end
```

Uncertain timeouts need reconciliation, not a premature success cue. Late
responses after leaving the room must not play stale feedback. Local optimistic
reactions may keep a quiet tap acknowledgement; that does not become a saved
success celebration. No new offline mutation queue is introduced.

## 5. Player controls and walking

Proposed per-device settings, stored through the existing safe localStorage path:

| Control | Default / behaviour |
| --- | --- |
| Sound Effects | Preserve existing saved value and current on-by-default behaviour |
| Effects volume | Add a bounded slider; choose a conservative default after audition, preserve it while muted |
| Footsteps | New optional switch, **off by default**, subordinate to Sound Effects |

Missing new fields in existing settings receive valid defaults. Invalid values
are sanitized; blocked storage still supports session-only preferences. No
Supabase preference migration is needed.

Footsteps use distance actually travelled by the **local avatar after collision
checks**. A held key against a wall makes no steps. Do not infer steps from frame
count, keypresses or network movement packets. Reset the distance accumulator
after teleport, room/scene changes or edit/menu transitions. No steps while
idle, hidden or movement is disabled; partner interpolation and wandering pets
stay silent. Bound cadence/voices and keep the cue quiet. Already-supported
offline local walking may sound; it does not enable offline writes.

## 6. Checks and review evidence

- Engine unit tests: muted/unavailable/throwing APIs, gesture unlock and resume,
  hidden-page suppression, immediate mute cancellation, volume/default migration,
  expired dedupe entries, voice bounds and ended-node cleanup.
- Caller tests: no cues for disabled/no-op actions; preview versus confirmed save;
  failures/conflicts; no success on timeout; no stale response or Realtime echo;
  one reward/result cue; win/draw/loss; valid card actions and rapid repeat taps.
- Walking tests: actual distance, collision-blocked movement, teleports, room
  changes, menu/edit/hidden state, opt-out and cleanup; no remote/pet footsteps.
- Browser checks: preferences persist; offline cached app needs no audio download;
  audio blocked/unavailable does not break rotation or other gameplay.
- Listening review: balance, harshness, overlap and repeated play fatigue; actual
  iPhone Safari/installed PWA, headphones, system volume/silent switch and
  background/call recovery. Record tested device/OS and observed limitations.
  Mocked APIs and automated WebKit do not prove audible physical-device behaviour.
- Inspect existing guide claims against observed devices; update guidance based
  on evidence instead of promising identical silent-switch behaviour everywhere.

**Current implementation status:** the shared Phase 3 engine and controls are
implemented. Legacy callers remain compatible and use the selected PCM library
with oscillator fallback. Operation-ID/scope enforcement is available; moving
action callers and removing duplicate global wallet cues is Phase 5. Actual
listening/device outcomes remain unverified. Ask before audition/preview or
temporary test services. The main tracker owns phase status and the linked
Phase 3 evidence distinguishes actual native passes, capability skips and
remaining physical-device/CI checks.

Implementation references: [Web Audio best practices](https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API/Best_practices),
[AudioContext resume](https://developer.mozilla.org/en-US/docs/Web/API/AudioContext/resume),
and [AudioContext state/interruption](https://developer.mozilla.org/en-US/docs/Web/API/BaseAudioContext/state).
