"""Build #21's offline audit and drawing guides; never write production assets.

Run the TS catalogue exporter first. Uses the existing Pillow 13 art environment.
--check compares generated review files without overwriting them. Copy drawing
starters outside this generated directory before editing them.
"""

import argparse
import base64
import hashlib
import html
import io
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from PIL import __version__ as pillow_version

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/issue-21/phase-1"
ARCHIVES = {
    "art/raw/issue-2-research/limezu-free-v2.2.zip": "1e38aae8896ec14764a5484a6d6a90a5026c233560ee97865dc8751053fba7f0",
    "art/raw/issue-5-research/bumblebee-customizable-character-pack.zip": "06520a1bee81f59742d440ba157df0e2988582642da4a5ea5ae23be563680f01",
}
LEGACY = [
    ("char_01", "Luke", "Alex", "GuyBlonde", "blonde", {}),
    ("char_02", "Max", "Bob", "GuyBrunette", "brunette", {}),
    ("char_03", "Chloe", "Amelia", "GirlBlonde", "blonde", {}),
    (
        "char_04",
        "Ella",
        "Amelia",
        "GirlBrunette",
        "brunette",
        {(168, 83, 119): (62, 104, 168), (185, 93, 114): (88, 132, 196)},
    ),
]
RAMPS = {
    "blonde": [(246, 222, 138), (232, 196, 98), (214, 172, 78), (188, 142, 58)],
    "brunette": [(150, 106, 76), (122, 80, 56), (94, 60, 42), (68, 44, 34)],
}
HAIR = {
    "Alex": [(186, 141, 94), (149, 115, 80), (141, 112, 81), (138, 101, 82)],
    "Amelia": [(186, 141, 94), (149, 115, 80), (141, 112, 81), (138, 101, 82)],
    "Bob": [(113, 107, 110), (93, 88, 95), (85, 81, 87)],
}
BG, PANEL, INK, MUTED, PINK = "#F3EEFF", "#FFFFFF", "#3A2E4F", "#675B78", "#E8527A"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def png(image):
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def read_image(data):
    with Image.open(io.BytesIO(data)) as source:
        return source.convert("RGBA")


def recolour(image, source, ramp, extra):
    # Same recipe as make_characters.py, checked against every shipped idle/run pixel.
    colours = sorted(
        HAIR[source],
        key=lambda c: sum(a * b for a, b in zip(c, (0.299, 0.587, 0.114))),
        reverse=True,
    )
    mapping = {
        c: RAMPS[ramp][round(i * 3 / (len(colours) - 1))] for i, c in enumerate(colours)
    }
    mapping.update(extra)
    result = image.copy()
    result.putdata(
        [
            (*mapping.get(p[:3], p[:3]), p[3]) if p[3] else p
            for p in image.get_flattened_data()
        ]
    )
    return result


def text(draw, xy, value, size=14, fill=INK):
    draw.text(xy, value, font=ImageFont.load_default(size=size), fill=fill)


def panel(image, box, title):
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(box, radius=10, fill=PANEL)
    text(draw, (box[0] + 12, box[1] + 10), title, 16)


def paste_scaled(target, image, xy, scale):
    enlarged = image.resize(
        (image.width * scale, image.height * scale), Image.Resampling.NEAREST
    )
    target.paste(enlarged, xy, enlarged)


def build():
    if pillow_version != "13.0.0":
        raise ValueError("Use art/raw/.venv-art with Pillow 13.0.0")
    audit_bytes = (OUT / "catalogue.json").read_bytes()
    audit = json.loads(audit_bytes)
    inputs = {"docs/issue-21/phase-1/catalogue.json": sha(audit_bytes)}
    for path, expected in audit["inputs"].items():
        if sha((ROOT / path).read_bytes()) != expected:
            raise ValueError(f"Stale catalogue input; rerun TS exporter: {path}")
    for path, expected in ARCHIVES.items():
        if sha((ROOT / path).read_bytes()) != expected:
            raise ValueError(f"Unreviewed archive: {path}")
        inputs[path] = expected
    for path in [
        "frontend/scripts/make_characters.py",
        "frontend/scripts/build_sit_sleep_audit.py",
        "frontend/scripts/review_furniture_interactions.ts",
        "docs/issue-2/licenses/limezu-free.txt",
        "docs/issue-5/bumblebee/License_CC0.txt",
    ]:
        inputs[path] = sha((ROOT / path).read_bytes())
    output, samples, source_records = {}, [], []
    with zipfile.ZipFile(ROOT / next(iter(ARCHIVES))) as archive:
        licence = (
            archive.read("Modern tiles_Free/LICENSE.txt")
            .decode()
            .replace("\r\n", "\n")
            .strip()
        )
        if (
            licence
            != (ROOT / "docs/issue-2/licenses/limezu-free.txt").read_text().strip()
        ):
            raise ValueError("LimeZu licence does not match permission record")
        for key, name, source, filename, ramp, extra in LEGACY:
            for action in ["idle_anim", "run"]:
                path = f"Modern tiles_Free/Characters_free/{source}_{action}_16x16.png"
                derived = recolour(read_image(archive.read(path)), source, ramp, extra)
                shipped_path = (
                    f"frontend/public/assets/limezu/characters/{filename}_{action}.png"
                )
                shipped_bytes = (ROOT / shipped_path).read_bytes()
                inputs[shipped_path] = sha(shipped_bytes)
                shipped = read_image(shipped_bytes)
                if (
                    derived.size != shipped.size
                    or derived.tobytes() != shipped.tobytes()
                ):
                    raise ValueError(
                        f"Recolour recipe does not match shipped look: {shipped_path}"
                    )
            for action, width in [("sit", 32), ("sit2", 32), ("sit3", 16)]:
                path = f"Modern tiles_Free/Characters_free/{source}_{action}_16x16.png"
                data = archive.read(path)
                image = recolour(read_image(data), source, ramp, extra)
                if image.size != (width * 12, 32):
                    raise ValueError(f"Unexpected source pose layout: {path}")
                for index in range(12):
                    if (
                        image.crop(
                            (index * width, 0, (index + 1) * width, 32)
                        ).getbbox()
                        is None
                    ):
                        raise ValueError(f"Empty pose cell: {path} {index}")
                record = {
                    "key": key,
                    "name": name,
                    "action": action,
                    "frameWidth": width,
                    "frameHeight": 32,
                    "frames": 12,
                    "groups": [6, 6],
                    "groupMeaning": "A/B source sequence; facing/seat anchors require Phase 2 review",
                    "source": path,
                    "sourceSha256": sha(data),
                    "license": "LimeZu non-commercial",
                    "status": "Recoloured existing source for review; not a new authored pose or game asset",
                }
                source_records.append(record)
                samples.append((record, image))
    with zipfile.ZipFile(ROOT / list(ARCHIVES)[1]) as archive:
        actions = sorted(
            {p.split("/")[1] for p in archive.namelist() if p.endswith(".png")}
        )
        if "Sit" in actions or "Sleep" in actions:
            raise ValueError(
                "Bumblebee action inventory changed; review before claiming missing poses"
            )
        embedded = archive.read("32x32 Customizable Character Pack/License_CC0.txt")
        retained = (ROOT / "docs/issue-5/bumblebee/License_CC0.txt").read_bytes()

        def normalise(value):
            return value.decode("utf-8-sig").replace("\r", "").strip()

        if normalise(embedded) != normalise(retained):
            raise ValueError("Bumblebee licence differs from retained notice")
        bodies = Image.new("RGB", (1100, 80 + len(actions) * 100), BG)
        painter = ImageDraw.Draw(bodies)
        text(painter, (20, 16), "Bumblebee source actions | body layer only", 22)
        text(
            painter,
            (20, 46),
            "All eight actions / four facings. No dedicated sit or sleep action; clothing/hair are not composed here.",
            14,
        )
        bumblebee_records = []
        for row, action in enumerate(actions):
            y = 80 + row * 100
            text(painter, (12, y + 30), action, 16)
            for col, direction in enumerate(["Right", "Back", "Left", "Front"]):
                path = f"32x32 Customizable Character Pack/{action}/Character/Character_{action}_{direction}-Sheet.png"
                data = archive.read(path)
                sheet = read_image(data)
                if sheet.height != 160 or sheet.width % 32:
                    raise ValueError(f"Unexpected Bumblebee body layout: {path}")
                x = 150 + col * 238
                text(painter, (x, y), direction, 12, MUTED)
                paste_scaled(
                    bodies, sheet.crop((0, 0, sheet.width, 32)), (x, y + 24), 1
                )
                bumblebee_records.append(
                    {"source": path, "sha256": sha(data), "size": list(sheet.size)}
                )
        output["bumblebee-actions.png"] = png(bodies)

    # Contact sheet uses all 144 source cells; wide poses retain their real width.
    contact = Image.new("RGB", (1120, 1220), BG)
    draw = ImageDraw.Draw(contact)
    text(draw, (20, 16), "Existing sitting art | current character colours", 23)
    text(
        draw,
        (20, 48),
        "Source derivatives only, 2x nearest-neighbour. A/B are source groups, not approved facings.",
        14,
    )
    text(
        draw,
        (20, 71),
        "sit and sit2: 32x32 cells. sit3: 16x32 cells. New sleep/transition frames still need drawing.",
        14,
    )
    for i, (record, image) in enumerate(samples):
        y = 103 + i * 92
        panel(
            contact,
            (12, y, 1108, y + 84),
            f"{record['name']} / {record['action']} / {record['frameWidth']}x32",
        )
        for group in range(2):
            x = 270 + group * 414
            text(
                draw,
                (x, y + 2),
                f"Group {'AB'[group]}: frames {group * 6}-{group * 6 + 5}",
                12,
                MUTED,
            )
            strip = image.crop(
                (
                    group * 6 * record["frameWidth"],
                    0,
                    (group + 1) * 6 * record["frameWidth"],
                    32,
                )
            )
            paste_scaled(contact, strip, (x, y + 18), 2)
    output["source-sitting.png"] = png(contact)

    characters = Image.new("RGB", (1040, 790), BG)
    draw = ImageDraw.Draw(characters)
    text(draw, (20, 16), "Eight existing looks | preserve identity and pixel scale", 22)
    text(
        draw,
        (20, 48),
        "Each facing: native 1x + 2x inspection. Sitting/sleeping artwork is not installed in the game.",
        14,
    )
    refs = {}
    for i, character in enumerate(audit["characters"]):
        layout = character["layout"]
        width, height = layout["width"], layout["height"]
        idle = character["sheets"]["idle"]
        data = (ROOT / idle["path"]).read_bytes()
        if sha(data) != idle["sha256"]:
            raise ValueError(f"Changed character source: {idle['path']}")
        inputs[idle["path"]] = sha(data)
        sheet = read_image(data)
        if sheet.size != (width * layout["framesPerDirection"] * 4, height):
            raise ValueError(f"Unexpected character layout: {character['key']}")
        y = 82 + i * 87
        panel(
            characters,
            (12, y, 1028, y + 80),
            f"{character['name']} / {character['family']}",
        )
        row = Image.new("RGBA", (width * 4, height))
        for j, direction in enumerate(["right", "up", "left", "down"]):
            offset = j * layout["framesPerDirection"] * width
            frame = sheet.crop((offset, 0, offset + width, height))
            row.paste(frame, (j * width, 0))
            x = 300 + j * 178
            text(draw, (x, y + 2), direction, 12, MUTED)
            paste_scaled(characters, frame, (x, y + 40), 1)
            paste_scaled(characters, frame, (x + width + 8, y + 10), 2)
        refs[character["key"]] = row
    output["characters.png"] = png(characters)

    crops = []
    for item in audit["items"]:
        for view in item["views"]:
            sheet = read_image((ROOT / view["path"]).read_bytes())
            rect = view["sprite"]
            x, y, w, h = (rect[k] for k in ["x", "y", "w", "h"])
            if x < 0 or y < 0 or x + w > sheet.width or y + h > sheet.height:
                raise ValueError(f"Invalid furniture crop: {item['key']}")
            crop = sheet.crop((x, y, x + w, y + h))
            if view["flipped"]:
                crop = crop.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if not crop.getbbox():
                raise ValueError(f"Empty furniture view: {item['key']}")
            crops.append((item, view, crop))
    furniture = Image.new("RGB", (1200, 70 + ((len(crops) + 5) // 6) * 190), BG)
    draw = ImageDraw.Draw(furniture)
    text(
        draw,
        (20, 14),
        f"{len(audit['items'])} furniture candidates / {len(crops)} current views including flips",
        22,
    )
    text(
        draw,
        (20, 44),
        "2x source crops. No pose anchors or capacities are approved by this sheet.",
        14,
    )
    for i, (item, view, crop) in enumerate(crops):
        x, y = (i % 6) * 200, 70 + (i // 6) * 190
        draw.rounded_rectangle((x + 4, y + 4, x + 196, y + 186), radius=10, fill=PANEL)
        text(draw, (x + 12, y + 12), item["key"], 12)
        text(
            draw,
            (x + 12, y + 29),
            f"{view['rotation']} deg / {'flip' if view['flipped'] else 'normal'}",
            12,
            MUTED,
        )
        paste_scaled(furniture, crop, (x + (200 - crop.width * 2) // 2, y + 46), 2)
    output["furniture-views.png"] = png(furniture)

    storyboard = Image.new("RGB", (1120, 460), BG)
    draw = ImageDraw.Draw(storyboard)
    text(draw, (20, 16), "Tap > approach > pose > leave", 24)
    text(
        draw,
        (20, 48),
        "Interaction storyboard only. The dashed pose is intentionally undrawn; this is not a game screenshot.",
        14,
    )
    luke = refs["char_01"].crop((48, 0, 64, 32))
    sofa = next(
        c
        for item, view, c in crops
        if item["key"] == "sofa_cozy_rose"
        and view["rotation"] == 0
        and not view["flipped"]
    )
    stages = [
        ("1. Tap furniture", "Choose nearest free reachable spot."),
        ("2. Walk to approach", "Reserve before walking; cancel freely."),
        ("3. Hold the pose", "Approved art goes here. Partner sees it."),
        ("4. Stand up / walk", "Release immediately; exit on free floor."),
    ]
    for i, (title, subtitle) in enumerate(stages):
        x = 12 + i * 276
        panel(storyboard, (x, 90, x + 264, 440), title)
        text(draw, (x + 12, 123), subtitle[:39], 11, MUTED)
        paste_scaled(storyboard, sofa, (x + 58, 210), 3)
        draw.rectangle((x + 90, 314, x + 138, 362), outline="#7FD6B2", width=3)
        text(draw, (x + 48, 382), "Clear floor / safe exit", 13)
        if i == 2:
            draw.rectangle((x + 92, 186, x + 140, 254), outline=PINK, width=3)
            text(draw, (x + 82, 164), "POSE TO DRAW", 12, PINK)
        else:
            paste_scaled(
                storyboard,
                luke,
                (x + (48 if i == 0 else 98 if i == 1 else 174), 294),
                2,
            )
    output["storyboard.png"] = png(storyboard)

    for key, label in [("char_01", "luke"), ("char_05", "ari")]:
        reference = refs[key]
        output[f"drawing-starters/{label}-reference.png"] = png(reference)
        palette = sorted({p[:3] for p in reference.get_flattened_data() if p[3]})
        palette_image = Image.new("RGB", (16 * len(palette), 16))
        painter = ImageDraw.Draw(palette_image)
        for i, colour in enumerate(palette):
            painter.rectangle((i * 16, 0, i * 16 + 15, 15), fill=colour)
        output[f"drawing-starters/{label}-palette.png"] = png(palette_image)
        for action, cell in [("sit", 32), ("sleep", 48)]:
            # A separate guide keeps labels/grid out of the editable transparent art.
            output[f"drawing-starters/{label}-{action}-blank.png"] = png(
                Image.new("RGBA", (cell * 4, cell * 4))
            )
            guide = Image.new("RGB", (cell * 4 + 90, cell * 4 + 30), BG)
            painter = ImageDraw.Draw(guide)
            for row, direction in enumerate(["right", "up", "left", "down"]):
                text(painter, (2, 35 + row * cell), direction, 12)
                for col in range(4):
                    x, y = 90 + col * cell, 30 + row * cell
                    painter.rectangle(
                        (x, y, x + cell - 1, y + cell - 1), outline="#C9BDD8"
                    )
                    painter.line(
                        (x + cell // 2, y, x + cell // 2, y + cell - 1), fill="#E5DDED"
                    )
            for col, title in enumerate(["enter", "hold A", "hold B", "exit"]):
                text(painter, (90 + col * cell, 6), title, 9)
            output[f"drawing-starters/{label}-{action}-guide.png"] = png(guide)

    def figure(filename, caption):
        return f'<figure><img src="{filename}" alt="{html.escape(caption)}"><figcaption>{html.escape(caption)}</figcaption></figure>'

    options = "".join(
        f'<option value="{i}">{r["name"]}: {r["action"]} ({r["frameWidth"]}x32)</option>'
        for i, (r, _) in enumerate(samples)
    )
    js_samples = [
        {
            "width": r["frameWidth"],
            "uri": "data:image/png;base64," + base64.b64encode(png(im)).decode(),
        }
        for r, im in samples
    ]
    output["index.html"] = (
        """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'">
<title>Issue 21 | Phase 1 art review</title><style>
:root{color-scheme:light;--ink:#3a2e4f;--paper:#f3eeff;--line:#c9bdd8;--pink:#e8527a}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 system-ui,sans-serif}
main{max-width:1160px;margin:auto;padding:24px}h1,h2{line-height:1.2}section{margin:28px 0;padding:20px;background:white;border:2px solid var(--line);border-radius:12px}
.badge{display:inline-block;background:#ffd86b;padding:4px 12px;border-radius:6px;font-weight:700}a{color:#78304b}figure{margin:20px 0}figure img{display:block;max-width:100%;height:auto;image-rendering:pixelated;border:1px solid var(--line)}figcaption,small{color:#675b78}
button,select{font:inherit;min-height:44px;padding:8px;margin:5px;border:2px solid var(--line);border-radius:6px;background:var(--paper);color:var(--ink)}button:focus-visible,select:focus-visible,a:focus-visible{outline:3px solid var(--pink);outline-offset:3px}
canvas{width:192px;height:192px;image-rendering:pixelated;display:block;background:var(--paper);margin:16px 0}.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}table{border-collapse:collapse;width:100%}td,th{padding:10px;text-align:left;border-bottom:1px solid var(--line)}
@media(max-width:600px){main{padding:12px}section{padding:12px}h1{font-size:26px}}
</style><main><span class="badge">Phase 1 / review A pending</span><h1>Sit and sleep: keep the characters we love</h1>
<p>Offline audit and drawing kit. Existing source art is labelled below. No new sitting/sleeping interaction has been added to the game.</p>
<p><a href="../../ISSUE_21_PHASE_1_AUDIT.md">Audit and decisions</a> · <a href="../../ISSUE_21_DRAWING_GUIDE.md">Drawing instructions</a> · <a href="catalogue.json">Exact furniture/character inventory</a></p>
<section><h2>1. Existing character styles</h2>"""
        + figure(
            "characters.png",
            "Existing idle references: all eight characters, four facings. Native + 2x inspection.",
        )
        + """</section>
<section><h2>2. Existing sitting art, matched to current colours</h2><p>Four LimeZu looks can reuse these source sequences. Their anchors and A/B facing meanings still need furniture testing. Bumblebee sitting and all sleep/entry/exit poses need drawing.</p>
<label for="sample">Source sequence</label><select id="sample">"""
        + options
        + """</select><label for="group">Source group</label><select id="group"><option value="0">A (frames 0–5)</option><option value="1">B (frames 6–11)</option></select><canvas width="32" height="32" id="pose" role="img" aria-label="Selected source sitting frame"></canvas>
<div class="row"><button id="play" type="button">Play source loop</button><button id="step" type="button">Next frame</button><label for="speed">Audition speed</label><select id="speed"><option value="6">6 FPS</option><option value="2">2 FPS (slow)</option></select><output id="frame" aria-live="off"></output></div>
<p><small>Paused initially. Manual playback only; hidden tabs pause. FPS is for inspection, not approved gameplay timing. Frames 0–5 = group A; 6–11 = group B. This is source playback, not a new transition animation.</small></p>"""
        + figure(
            "source-sitting.png",
            "All 144 source-derived sitting cells; no artwork installed in the game.",
        )
        + figure(
            "bumblebee-actions.png",
            "Bumblebee body-layer audit across all actions/facings; not the clothed production characters.",
        )
        + """</section>
<section><h2>3. Furniture views to cover</h2><p>Every current supported rotation and horizontal flip is included. Two-person capacity is a proposal in the audit, not inferred from a Shop name or grid size.</p>"""
        + figure(
            "furniture-views.png",
            "26 furniture candidates / 84 current views, including flips. Anchors unapproved.",
        )
        + """</section>
<section><h2>4. How it should feel</h2>"""
        + figure(
            "storyboard.png",
            "Concept only: tap, approach, approved pose, safe exit. Pink box marks undrawn artwork.",
        )
        + """<p>Blocked route or occupied seat: explain and remain movable. Floor tap, keyboard, Stand up, Edit, room change or interruption: cancel immediately.</p></section>
<section><h2>5. Draw the missing poses</h2><p>Start with Luke and Ari. Copy the starter files into your own working folder before editing: generated review files are replaced by regeneration.</p>
<table><tr><th>Character</th><th>Reference / palette</th><th>Sit (32px cells)</th><th>Sleep (48px cells)</th></tr>"""
        + "".join(
            f'<tr><td>{label.title()}</td><td><a href="drawing-starters/{label}-reference.png">Reference</a> / <a href="drawing-starters/{label}-palette.png">Palette</a></td><td><a href="drawing-starters/{label}-sit-blank.png">Transparent sheet</a> / <a href="drawing-starters/{label}-sit-guide.png">Guide</a></td><td><a href="drawing-starters/{label}-sleep-blank.png">Transparent sheet</a> / <a href="drawing-starters/{label}-sleep-guide.png">Guide</a></td></tr>'
            for label in ["luke", "ari"]
        )
        + """</table><p>Blank sheets are intentionally transparent. Draw at native resolution, keep head/hair/clothes and palette, bend legs for sitting, redraw the body for lying. Do not stretch or rotate the standing sprite.</p><p>Next: review two characters on a sofa, bed and stool before expanding to eight.</p></section>
<p>No server, backend, audio, telemetry or network requests. Close this file to stop source playback.</p></main><script>
const samples = """
        + json.dumps(js_samples)
        + """;
const $ = (id) => document.getElementById(id);
const canvas = $('pose'), ctx = canvas.getContext('2d');
let frame = 0, playing = false, pending = 0, previous = 0, version = 0, sprite = null;
function draw() { ctx.clearRect(0, 0, 32, 32); ctx.imageSmoothingEnabled = false; if (sprite) { const w = samples[Number($('sample').value)].width; ctx.drawImage(sprite, frame*w, 0, w, 32, (32-w)/2, 0, w, 32); } $('frame').textContent = `Frame ${frame} / group ${frame < 6 ? 'A' : 'B'}`; }
function pause() { playing = false; cancelAnimationFrame(pending); pending = 0; $('play').textContent = 'Play source loop'; }
function advance() { const start = Number($('group').value)*6; frame = start+(frame-start+1)%6; draw(); }
function tick(now) { if (!playing) return; if (now-previous >= 1000/Number($('speed').value)) { advance(); previous = now; } pending = requestAnimationFrame(tick); }
function load() { pause(); sprite = null; frame = Number($('group').value)*6; draw(); const current = ++version; const next = new Image(); next.onload = () => { if (current === version) { sprite = next; draw(); } }; next.src = samples[Number($('sample').value)].uri; }
$('sample').addEventListener('change', load);
$('group').addEventListener('change', load);
$('play').addEventListener('click', () => { if (playing) pause(); else if (sprite) { playing = true; previous = performance.now(); $('play').textContent = 'Pause'; pending = requestAnimationFrame(tick); } });
$('step').addEventListener('click', () => { pause(); advance(); });
document.addEventListener('visibilitychange', () => { if (document.hidden) pause(); });
window.addEventListener('pagehide', pause);
load();
</script></html>"""
    ).encode()
    manifest = {
        "schemaVersion": 1,
        "status": "Phase 1 evidence; review A pending; no runtime poses",
        "inputs": inputs,
        "archiveHashes": ARCHIVES,
        "sourcePoses": source_records,
        "bumblebeeActions": actions,
        "bumblebeeBodySources": bumblebee_records,
        "pixelMatchedShippedSheets": 8,
        "sourcePoseCells": 144,
        "furnitureCandidates": len(audit["items"]),
        "furnitureViewsIncludingFlips": len(crops),
        "drawingRows": ["right", "up", "left", "down"],
        "drawingColumns": ["enter", "hold A", "hold B", "exit"],
        "drawingStatus": "Transparent starter sheets only; no new drawn frames",
        "outputs": {
            path: {"sha256": sha(data), "bytes": len(data)}
            for path, data in sorted(output.items())
        },
    }
    output["evidence.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    outputs = build()
    for relative, data in outputs.items():
        destination = OUT / relative
        if args.check:
            if not destination.exists() or destination.read_bytes() != data:
                raise ValueError(f"Stale review artifact: {destination}")
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
    print(
        f"{'Checked' if args.check else 'Wrote'} {len(outputs)} review artifacts; "
        "8 shipped recolours matched; 144 source pose cells; no game assets written."
    )


if __name__ == "__main__":
    main()
