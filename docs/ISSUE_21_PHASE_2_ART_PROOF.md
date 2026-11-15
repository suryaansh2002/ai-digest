# Issue #21 — Phase 2: both styles and full action sequences

The user authorized closing the Phase 1 audit and completing the recommended
visual proof, covering both current art styles and creating missing animations.
No new editor/plugin is necessary: the existing pinned art toolchain can produce
editable native-pixel recipes and reproducible PNGs. No extension was installed.

**Implementation and temporary renderer verification complete; visual review B pending.**
The user approved one isolated loopback artwork server and sequential Chromium/
WebKit checks. Both engines pass and all owned processes are stopped. No Phase 3
production adoption or gameplay controller is included in this checkpoint.

## Preview

- [Self-contained, offline sequence gallery](issue-21/phase-2/index.html).
- [All eight looks: standing, lowering, sitting, rising, reclining and sleeping](issue-21/phase-2/all-styles-sequences.png).
- [Native pose atlas](issue-21/phase-2/poses.png) and
  [frame/origin/provenance descriptions](issue-21/phase-2/proof.json).
- Actual Phaser captures: [mixed-style sofa](issue-21/phase-2/chromium/phaser-mixed-sofa.png),
  [shared bed](issue-21/phase-2/chromium/phaser-mixed-bed.png),
  [Bumblebee stool transition](issue-21/phase-2/webkit/phaser-stool-transition.png),
  [phone-width proof](issue-21/phase-2/webkit/phone-phaser-proof.png).
- Broader composition: [mixed-style sofa turns](issue-21/phase-2/chromium/mixed-style-sofa-turns.png)
  and [paired bed/flip](issue-21/phase-2/webkit/mixed-style-bed.png).
- Phaser source: `frontend/art-e2e/pose-styles.html` (needs the approved temporary
  artwork server; double-clicking that TypeScript entry is not a working preview).

The offline gallery opens directly from disk without a server. Choose A/B
appearances, furniture, turn, flip and occupied spots. **Whole interaction** plays
the choreography; select Standing, Lower/recline, Held sit/sleep or Get up to
inspect a stage. Use slow playback/frame stepping and reduced motion.
**Stand now** immediately selects the standing proof state.

## What is covered

| Family | Looks | Artwork |
| --- | --- | --- |
| LimeZu | Luke, Max, Chloe, Ella | Existing sitting loops; lying-body candidates; new crouching and partly reclining in-betweens; standing/walking from current source sheets. |
| Ordinary Bumblebee | Ari, Bea, Kai, Noor | New bent-leg/folded-garment sitting poses in four directions, compact/full sleeping poses, closed eyes and transitional drawings; source hair/face/clothes retained at native scale. |

```mermaid
flowchart LR
    A[Stand] --> B[Approach]
    B --> C[Lower or recline]
    C --> D[Sit or sleep]
    D --> E[Rise]
    E --> F[Walk away and restore standing]
```

- Eight looks, two families, all 84 existing item/view decisions. The same eight
  unsuitable sideways-armchair views stay blocked, with zero pose spots.
- Sofa, double-bed and stool focus in the actual-engine proof. The full offline
  gallery provides the broader composition matrix, without claiming that Phase 3
  production geometry/pose approval is complete.
- A/B positions are independent. Front/rear pair spacing is widened for the
  Bumblebee head silhouettes; characters are never shrunk to fit furniture.
- Three entry and three exit samples audition a **240ms** transition in each
  direction. This is a review timing, not an input lock or final approval.
- Entry endpoints match the held pose. Exit endpoints restore the native standing
  image, identity and label/ring behavior in the renderer proof.
- Reduced motion shows a held still; Stand now remains available. No automatic
  sound, camera shake or decorative sprite scaling is introduced.

This is **choreographed visual movement**, not A* pathfinding, collision,
reservation, occupied-room interaction or two-device synchronization. Those remain
later phases. Art covers both families; passing automation cannot decide whether
the new knees, recline, folded clothing or perspective look natural to the user.

## Source and drawing architecture

`pose_style_art.py` contains the pixel recipes, separate from packaging and the
viewer. New Bumblebee head/clothing layers are reconstructed from the pinned
original archive and checked pixel for pixel against the shipped Idle frames in
all four directions before drawing. Closed eyes replace the underlying eye
placeholders; the head/hair silhouette stays native. Missing directional shoe
sample points use the nearest opaque source colour instead of erasing a foot.

The builder reuses the previous LimeZu source audit and existing furniture art.
It adds new folded knees, garment folds, resting limbs and partly reclined frames;
it does not rotate or stretch a complete standing bitmap. Each frame has its own
origin and opaque bounds. Identical pixels share an atlas cell, keeping base RGBA
storage below 5MB in the proof; this is not a measurement of browser/GPU memory or
physical iPhone performance.

One typed choreography helper drives both the offline canvas gallery and Phaser
proof. Approach uses the opposite-facing walking reference, while walking away
uses the furniture-facing direction. This prevents the preview from walking
backwards toward its destination. Turning/flipping furniture changes the approach
direction and projected positions while retaining semantic A/B identities.

The isolated engine proof uses the real `FurnitureLayer`, current native idle/run
`Avatar`, room tiles and fonts. Pose sprites/foreground crops/labels are isolated
proof objects. It does **not** modify the production Avatar/RoomScene or extend the
production movement enum. Only two actors exist, atlas frames are registered once,
overlays are destroyed on view changes, and teardown is idempotent.

## Verification status

- Python native-art checks cover head identity in all Bumblebee directions,
  source palettes, nonempty/native frames, distinct transitions/endpoints,
  deduplication/resource budget, pair spacing and opaque colour sampling.
- TypeScript checks cover the full phase order, entry/exit timing, frame/origin
  continuity, stage scrubbing, immediate standing under reduced motion, mirrored
  approaches, stable A/B selection and frame coverage for all eight looks.
- Both engines pass **672 character/view gallery cases and 240 actual Phaser
  character/item/phase cases**, eight paired sofa turns/flips, 40 repeated
  appearance changes with no texture/child growth, reduced-motion stills,
  immediate Stand now, phone-width fit and teardown. External requests: zero.
  [Chromium receipt](issue-21/phase-2/chromium/checks.json) and
  [WebKit receipt](issue-21/phase-2/webkit/checks.json) pin the same input evidence.
- Chromium passed first. WebKit exposed a test-guard defect: it routes Phaser's
  owned blob image URLs through interception, where Chromium bypasses it. The
  guard now allows only blobs from that owned origin; other external traffic
  remains blocked. Resumed **WebKit only**, retaining completed Chromium results.
  No application/loader workaround was added.
- Screenshots were inspected for both styles, layering, shared sofa/bed and the
  stool transition. These are isolated-engine captures, not production gameplay
  or proof of physical iPhone performance. All owned services/browsers stopped.
- Visual approval B remains pending. Physical iPhone acceptance is unperformed.

Commands from the repository root with pinned Node and Pillow:

```powershell
frontend/node_modules/.bin/tsx.cmd frontend/scripts/export_pose_style_runtime.ts
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_pose_style_proof.py
# Compare generated outputs without writing:
frontend/node_modules/.bin/tsx.cmd frontend/scripts/export_pose_style_runtime.ts --check
art/raw/.venv-art/Scripts/python.exe frontend/scripts/build_pose_style_proof.py --check
art/raw/.venv-art/Scripts/python.exe -m unittest discover -s frontend/scripts/tests -p test_pose_style_art.py -v
Push-Location frontend
node_modules/.bin/vitest.cmd run tests/pose-style-runtime.test.ts --maxWorkers=2
Pop-Location
# Starts one owned temporary artwork server + browsers sequentially; ask first:
frontend/node_modules/.bin/tsx.cmd frontend/scripts/check_pose_style_proof.ts
# Resume only a remaining engine; do not repeat unchanged completed checks:
frontend/node_modules/.bin/tsx.cmd frontend/scripts/check_pose_style_proof.ts --engine=webkit
```

Generated outputs are disposable: copy before editing PNGs. Record manual art
adjustments in the recipes/editor sources, then regenerate. Source inputs and
outputs are pinned in [the evidence manifest](issue-21/phase-2/evidence.json).
LimeZu non-commercial derivative permissions and Bumblebee CC0 still apply;
existing furniture licences remain unchanged. No paid tool/service, hosted data,
schema, prices, shared ownership or production assets changed.

Next: review the art/timing with the user, then Phase 3 can adopt the accepted
recipes and validated item/view geometry. Keep
the complete feature on the existing issue branch and deliver one final PR.
