# Drawing sitting and sleeping poses in the existing styles

We can keep the characters already in the game and draw their missing poses.
Phase 1 supplies references and blank canvases; **new hand-drawn frames are not
complete yet**. Start with Luke and Ari, review the result, then expand to eight.

## Tools

Yes, you can edit pixel art inside VS Code. Two current options:

- [Luna Paint (`tyriar.luna-paint`)](https://marketplace.visualstudio.com/items?itemName=tyriar.luna-paint)
  edits PNGs and supports layers. Its publisher describes it as a preview release.
  Suitable for adjusting pixels or a sprite strip; do not assume it provides a
  complete animation timeline.
- [Pixel Art Editor (`LachyFS.pixel-art-editor`)](https://marketplace.visualstudio.com/items?itemName=LachyFS.pixel-art-editor)
  documents pencil, eraser, fill, eyedropper, selection and canvas resizing.
  Open an image and run **Open in Pixel Art Editor**. Its listed features do not
  establish animation-timeline support.

For creating a multi-frame animation, my recommendation is
[Piskel](https://www.piskelapp.com/): a free sprite editor with live animation
preview, adjustable frame delay and PNG sprite-sheet/GIF export. Draw/play there,
then keep the source and exported PNGs in this repo and review them in VS Code.
Its official site also links offline versions. Keep restricted source art within
the project/team; do not publish it as a public example.

These recommendations are based on the publishers' pages checked 2026-11-12,
not an installed/tested editor workflow. No extension, application or dependency
was installed; none of those pixel editors appeared in the current VS Code
extension inventory. We can test the chosen editor against these templates
before relying on its export behavior.

## Files to start with

In `docs/issue-21/phase-1/drawing-starters/`, each of `luke` and `ari` has:

| File | Purpose |
| --- | --- |
| `*-reference.png` | Current standing character in right/up/left/down order. |
| `*-palette.png` | Exact colours from that character's current reference pixels. |
| `*-sit-blank.png` | Transparent 128x128 sheet; sixteen 32x32 working cells. |
| `*-sit-guide.png` | Separate labelled grid; do not paint the grid into the artwork. |
| `*-sleep-blank.png` | Transparent 192x192 sheet; sixteen 48x48 working cells. |
| `*-sleep-guide.png` | Separate sleep grid. Final pose bounds will be reviewed. |

**Copy the files into `art/original/character-poses/<character>/` before editing.**
The review directory is generated; rerunning the audit replaces its files.
Keep the layered/editor source alongside exported PNGs, with a small README
recording artist, source character, licence, cell size, direction order and timing.

## A simple drawing workflow

```mermaid
flowchart LR
    A[Copy reference and blank sheet] --> B[Keep head, hair, clothes and palette]
    B --> C[Draw seated or lying body]
    C --> D[Add entry, hold and exit frames]
    D --> E[Preview on actual furniture]
    E --> F{Looks right at game size?}
    F -->|No| C
    F -->|Yes| G[Approve before drawing every character]
```

1. Work at **1x pixel resolution**, zoomed in with a hard 1px pencil. No smoothing,
   soft brush or rescaling. The room tile remains 16px; pose canvases can be wider.
2. Begin with the head/face/hair silhouette from the matching facing. Use the
   reference palette. Keep clothes recognisable and retain the current person.
3. For sitting, redraw hips, bent knees, hands and shoes. Check where the hips
   touch the cushion. Existing recoloured LimeZu sitting references are useful
   starting points; they have different cell widths and are not a standing sheet.
4. For sleeping, draw a genuinely lying body, resting arms and suitable closed
   eyes. Do not rotate a standing sprite. Preserve the current world pixel scale
   even if the drawing uses more horizontal space.
5. Align successive frames to one stable body anchor. Avoid the head/hips jumping
   sideways when a hold loop repeats. Keep per-pose anchors separate from the
   standing foot position.
6. Use the starter grid below. This is an audition layout, not a locked production
   atlas. Add intermediate frames only when the proof needs them. Hold A/B can be
   identical for a calm first still; do not invent exaggerated breathing motion.
7. Export a transparent PNG at **1x**. Retain the editable source. Check exact
   dimensions, cell boundaries, transparency and that no guide lines were exported.
8. Inspect the native-size result next to a real sofa/bed/stool, then a nearest-
   neighbour enlargement. Check the identity first, smoothness second.

```text
                  enter     hold A     hold B      exit
    right         [   ]     [   ]      [   ]       [   ]
    up            [   ]     [   ]      [   ]       [   ]
    left          [   ]     [   ]      [   ]       [   ]
    down          [   ]     [   ]      [   ]       [   ]

    Separate stand/run source -> entry -> held A/B -> exit -> stand/run
    Reduced motion: hold the approved still; no decorative loop required.
```

For a sheet editor, import the blank PNG and use the appropriate 32x32 or 48x48
grid. For a timeline editor, make individual native cells and export with four
columns using the documented ordering; verify the exporter does not trim or
reorder cells. A row/column arrangement alone does not define runtime animation
timings. Record those alongside the export for review.

## What we review together

- Does it still look like Luke/Ari at the normal room size?
- Do the hips rest on the seat and the body rest on the mattress?
- Are hands/legs/shoes clean, with no chopped pixels or stretching?
- Are furniture arms/back/blankets in front of the correct body parts?
- Does a two-person arrangement fit both styles without overlap?
- Are entry/exit short and calm, with immediate movement cancellation?
- Does the held/reduced-motion still read clearly without needing sound or Zzz?

Phase 2 provides the actual two-character furniture proof, normal/slow playback,
frame stepping and anchor comparisons. The Phase 1 gallery currently plays only
existing source sitting sequences; its blank templates are not a finished pose.

The later user-requested [rotation review](ISSUE_21_ROTATION_REVIEW.md) now shows
four-LimeZu sitting/sleep candidates on all existing furniture views, with
explicitly blocked illogical views. Its 16 new lying-body frames are editable
pixel recipes in `build_furniture_pose_review.py`; they remain unapproved and
are not production assets. The two-family proof and entry/exit art are unfinished.
