# Issue #109: which pieces turn, and why the rest do not

Every placeable piece now either turns or has a recorded decision, shown on screen when the piece is selected in
Edit (not only in a hover tooltip, which a phone never shows). The decisions live in
`frontend/src/game/rotationDecisions.ts`; `frontend/tests/rotation-decisions.test.ts` fails if a new Shop item is
neither turnable nor listed there, if a listed piece starts turning, or if a wall piece gains a turned view.
`docs/issue-3/facing-coverage.csv` has a `rotation_decision` column for every piece.

| Decision | Pieces | What the player sees |
| --- | --- | --- |
| turns | 37 (sofas, armchairs, beds, dining furniture, shelves, desks, rugs) | Rotate works |
| round | 20 (plants, floor lamps, vases, stools, round tables, globe) | "It looks the same from every side, so turning would change nothing." |
| wall | 31 (art, mirrors, windows, curtains, sconces, wall cupboards) | "This hangs on the wall, so it can't turn." |
| front-only | 65 | "Only its front is drawn so far, so it can't turn yet." |

## What is left: original side artwork for the front-only pieces

A turned copy of a front-on picture shows the wrong face, so these wait for genuine views (see docs/ASSETS.md).
Grouped by room:

- **Seating and tables** (10): Little sofa, Small table, Cream sofa, Tan loveseat, Oak table, Long bench, Oak dining bench, Upholstered bed bench, Cream coffee table, Compact reading sofa
- **Bedroom storage** (12): Wardrobe, Small dresser, Wide dresser, Cream nightstand, Oak double wardrobe, Cream double wardrobe, Oak chest of drawers, Wide cream dresser, Oak dressing table, Cream dressing table, Oak nightstand, Taupe nightstand
- **Kitchen** (13): Cream fridge, Kitchen stove, Kitchen counter, Kitchen sink unit, Charcoal fridge, Olive counter, Olive sink unit, Wide cream counter, Microwave counter, Blender counter, Coffee station, Water cooler, Steel utility drawers
- **Bathroom** (15): Cream bathtub, Bathroom toilet, Bathroom basin, Tall bathroom cabinet, Taupe bathroom drawers, Oak bathroom drawers, Cream bathroom drawers, Oak tall cabinet, Taupe tall cabinet, Clawfoot bathtub, Enclosed shower, Pedestal basin, Vintage bathroom toilet, Oak sink vanity, Slim linen locker
- **Study and living** (15): Bookshelf, Full bookshelf, Brick fireplace, Standing mirror, Small oak desk, Study chair, Tall study mirror, Computer workstation, Executive writing desk, Rolling office chair, Printer cabinet, Tall filing cabinet, Walnut TV, Oak record player, Little upright piano

No free artwork with these side views has been found. They need original drawings, so each group is its own
reviewable slice rather than part of this change.
