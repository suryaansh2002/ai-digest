# Room screen controls: design decision

## Issue #7 navigation update (2026-11-06)

Phase 3 builds on the dock decision below. Rooms now joins Nudge, Games and Edit
in the quiet thumb dock. The top room name is a noninteractive orientation label.
Furniture Edit and private style preview expose Rooms in their own controls,
using one room-list owner for the visible view. Shop keeps Change room.

Room cards summarize confirmed tile styles and a few furnishing icons. Connected
partner badges offer explicit Go there, without automatic following. Portrait
Edit controls wrap into two columns; short landscape keeps Done separate from
secondary controls. Edit reserves space below the canvas so controls cannot
intercept floor taps. Scope changes close old dialogs; keyboard focus stays within
the list and returns to its opener when possible. Reduced motion skips the short
new-room fade. See [Phase 3 evidence](ISSUE_7_PHASE_3_NAVIGATION.md).

The sections below record the earlier #42 decision and its measurements.

Issue #42. The Room screen had a pink button in each corner: **Rooms** (top-left), **Games** (top-right), **Nudge** (bottom-left) and **Edit room** (bottom-right). Each was added with its own feature and nobody designed the screen as a whole. This records what we looked at, what we chose and why.

## What it looked like

Measured on the running app (iPhone-sized viewports, buttons at 44px height):

| Viewport | Rooms | Games | Nudge | Edit room |
|---|---|---|---|---|
| 320 x 568 | x 12, y 72, 182 wide | x 221, y 72 | x 12, y 452 | x 196, y 452 |
| 390 x 844 | x 12, y 72, 182 wide | x 291, y 72 | x 12, y 728 | x 266, y 728 |
| 844 x 390 (landscape) | x 12, y 72 | x 745, y 72 | x 12, y 274 | x 720, y 274 |

Four identical pink buttons, one in each corner, all the same weight. On a phone the room itself only fills the middle band; the controls floated in the empty space above and below it, so the problem was not covering the room but **noise and no hierarchy**: with everything loud, nothing stood out. In Edit mode the layout changed again (Done in the top-right corner, far from the thumb).

## What people do here, and how often

| Job | How often | Weight |
|---|---|---|
| Be together: see your partner, the pets, the room | constantly | the hero (the canvas) |
| Know which room you are in, and switch | now and then, more as the house grows | orientation first, action second |
| Send a nudge | now and then, emotional | secondary, should feel warm |
| Play a game | occasional | secondary |
| Decorate (Edit) | occasional, in sessions | a mode, with its own toolbar |
| Shop, Pets, Feed, Quests | other tabs | already in the bottom bar |

## Principles

1. The room is the hero. Controls recede.
2. **One loud (primary) action at most.** Pink is reserved for it.
3. Frequent thumb actions live in the **bottom thumb zone**. The top is for orientation and status.
4. Group by meaning: *where* (rooms), *with each other* (nudge, games), *the room itself* (edit).
5. Icon plus label, at least 44px, nothing under the home indicator or the tab bar, no overlaps from 320pt wide up, portrait and landscape.
6. Colours from theme tokens only.
7. Room for growth: a new entry joins a group, it does not get a new corner.

## Options

**A. Dock.** One slim panel just above the tab bar holding icon-plus-label buttons: Nudge, Games, Edit. Rooms moves to a quiet chip in the header.

**B. Action tray.** A single small button bottom-right opens a tray with the actions. Cleanest picture, one extra tap for everything, and Nudge is no longer one tap away.

**C. Header switcher plus overflow.** House and room as one tappable title, everything else under "...". Quietest, but hides Nudge, which should be easy and fun.

|  | A. Dock | B. Tray | C. Overflow |
|---|---|---|---|
| Taps to Nudge / Games / Edit | 1 | 2 | 2 |
| Discoverable | yes, always visible | partly | no |
| Absorbs 3 or 4 more entries | yes (the dock grows; more than 5 become a "More" button) | yes | yes |
| Thumb zone | yes | yes | no |
| Cost | a bar over the empty bottom band | a button | hidden controls |

## Decision: A, the dock

```
 Normal mode                              Edit mode
+------------------------------------+   +------------------------------------+
| Review house          coins  flame  |   | Review house          coins  flame  |
| [ 🏠 Living room v ]                |   | [ 🏠 Living room v ]                |
|                                    |   |                                    |
|            the room               |   |            the room               |
|                                    |   |                                    |
|                                    |   | Selected: Sofa  Drag to move.      |
|   [ 💗 Nudge | 🎲 Games | ✏️ Edit ] |   | [Inventory][Flip][Store]   [ Done ]|
+------------------------------------+   +------------------------------------+
|  Room   Quests   Feed   Pets   Shop |   |  Room   Quests   Feed   Pets   Shop |
+------------------------------------+   +------------------------------------+
```

- **Rooms** becomes a quiet **chip** at the top-left: the house's "where am I", with the room name and a small arrow. Same list sheet as before.
- **Dock** (bottom-centre, above the tab bar): Nudge, Games and Edit as icon-plus-label buttons in one quiet panel. Games appears only when there are games; Nudge only when a partner has joined. A new entry is another button in the dock.
- **Edit mode:** the dock is replaced by the edit toolbar. The buttons (Inventory, Place, Cancel, Flip, Store) are **quiet**; **Done** is the one **pink primary** button, bottom-right, in the thumb zone (it used to be top-right).
- **Pink is only for the primary action:** nothing is pink in normal mode; Done is pink in Edit mode. Elsewhere pink keeps meaning "the thing to do" (Post, Save).
- New styles in the token system: `pixel-quiet` (secondary button), `pixel-chip` (the room chip) and `pixel-dock` with `dock-btn`.
- Accessible names are unchanged (Rooms, Nudge, Games, Edit room, Done), so screen readers and tests keep working.

## Not in this change

- Per-room themes and richer navigation (#7) and the garden (#9) will use the same chip and dock.
- The reconnect banner stays top-centre; it appears rarely.
