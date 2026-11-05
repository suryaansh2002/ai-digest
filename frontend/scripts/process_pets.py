"""Builds the pet sprite sheets from inkBubi's CC0 forest-animal sample (art/raw/, git-ignored) and
generates the colour-variant species by palette swap. Re-run any time:  python3 -I scripts/process_pets.py
Outputs public/assets/pets/<species>.png and src/game/petsMeta.json.

Sheet layout per species: 10 rows x 4 columns of equal frames.
Rows: idle_front, idle_left, idle_right, idle_back, run_front, run_left, run_right, run_back, sleep, play.
The first eight come straight from the art. `sleep` and `play` are derived from those frames (see add_behaviour_rows),
so every species, including the colour variants, supports them."""
import colorsys, json, re
from pathlib import Path
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "art/raw/inkbubi-forest-animals-free"
OUT = ROOT / "frontend/public/assets/pets"
META = ROOT / "frontend/src/game/petsMeta.json"
DOG_SHEET = ROOT / "art/original/dog/dog.png"  # original art (not from a pack), made by art/original/dog/make_dog.py
OUT.mkdir(parents=True, exist_ok=True)

DIRS = ["front", "left", "right", "back"]
BASES = {"doe": "doe", "fox": "fox", "frog": "frog", "owl": "owl", "squirrel": "squirle"}  # (pack folder is misspelt)

# Colour variants: (hue shift in degrees, saturation multiplier, value multiplier, value offset)
VARIANTS = {
    "fox_snow": ("fox", 0, 0.10, 1.15, 0.30),
    "frog_blue": ("frog", 85, 1.0, 1.05, 0.0),
    "squirrel_grey": ("squirrel", 0, 0.12, 1.0, 0.05),
    "doe_golden": ("doe", 8, 1.8, 1.35, 0.12),
    "owl_midnight": ("owl", 215, 0.9, 0.72, 0.0),
    "fox_shadow": ("fox", 250, 0.35, 0.55, 0.0),
}


def durations(folder: Path):
    d = {}
    for line in (folder / "durations.txt").read_text().splitlines():
        m = re.match(r"(\w+)\s*:\s*(\d+)ms", line)
        if m:
            d[m.group(1)] = int(m.group(2))
    return d


# Breathing while asleep: the idle side pose pressed low, rising and falling a little.
SLEEP_SQUASH = [0.68, 0.71, 0.74, 0.71]


def squash(frame: Image.Image, factor: float) -> Image.Image:
    """Scales the picture's height by `factor`, keeping its feet on the same line (nearest-neighbour keeps pixels crisp)."""
    box = frame.getbbox()
    out = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    if not box:
        return out
    crop = frame.crop(box)
    h = max(1, round(crop.height * factor))
    out.alpha_composite(crop.resize((crop.width, h), Image.NEAREST), (box[0], box[3] - h))
    return out


def frame_at(sheet: Image.Image, fw: int, fh: int, row: int, col: int = 0) -> Image.Image:
    return sheet.crop((col * fw, row * fh, (col + 1) * fw, (row + 1) * fh))


def add_behaviour_rows(sheet: Image.Image, fw: int, fh: int) -> Image.Image:
    """Returns the sheet with two more rows of 4 frames: sleep (row 8) and play (row 9).

    sleep: the side-on idle pose lying low, breathing. Draw it facing left; the game flips it for right.
    play:  the front idle pose bouncing and turning: normal, squashed, mirrored, mirrored and squashed."""
    out = Image.new("RGBA", (fw * 4, fh * 10), (0, 0, 0, 0))
    out.alpha_composite(sheet, (0, 0))
    side = frame_at(sheet, fw, fh, 1)
    for i, f in enumerate(SLEEP_SQUASH):
        out.alpha_composite(squash(side, f), (i * fw, 8 * fh))
    front = frame_at(sheet, fw, fh, 0)
    flipped = ImageOps.mirror(front)
    for i, frame in enumerate([front, squash(front, 0.82), flipped, squash(flipped, 0.82)]):
        out.alpha_composite(frame, (i * fw, 9 * fh))
    return out


def recolor(img: Image.Image, hue, sat, val, off):
    out = img.copy().convert("RGBA")
    px = out.load()
    for y in range(out.height):
        for x in range(out.width):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            # keep dark outlines dark and uncoloured-ish so the sprite stays readable
            outline = v < 0.28
            h = (h + hue / 360) % 1.0
            s = min(1.0, s * sat)
            v = min(1.0, max(0.0, v * val + (0 if outline else off)))
            nr, ng, nb = colorsys.hsv_to_rgb(h, s, v)
            px[x, y] = (round(nr * 255), round(ng * 255), round(nb * 255), a)
    return out


meta = {}
sheets = {}
for key, folder in BASES.items():
    f = RAW / folder
    dur = durations(f)
    first = Image.open(f / "idle_front_frame_0.png")
    fw, fh = first.size
    sheet = Image.new("RGBA", (fw * 4, fh * 8), (0, 0, 0, 0))
    counts = {}
    for row, (anim, d) in enumerate([(a, d) for a in ("idle", "run") for d in DIRS]):
        n = 0
        for i in range(4):
            p = f / f"{anim}_{d}_frame_{i}.png"
            if p.exists():
                im = Image.open(p).convert("RGBA")
                assert im.size == (fw, fh), (key, p.name, im.size)
                sheet.alpha_composite(im, (i * fw, row * fh))
                n += 1
        counts[f"{anim}_{d}"] = n
    sheets[key] = add_behaviour_rows(sheet, fw, fh)
    meta[key] = {"frameW": fw, "frameH": fh, "counts": {**counts, "sleep": 4, "play": 4},
                 "idleMs": dur.get("idle_front", 300), "runMs": dur.get("run_front", 150),
                 "sleepMs": 700, "playMs": 160}

# The dog is original art: a ready-made 8x4 sheet of 32x32 frames in the same row order.
dog = Image.open(DOG_SHEET).convert("RGBA")
assert dog.size == (128, 256), dog.size
sheets["dog"] = add_behaviour_rows(dog, 32, 32)
meta["dog"] = {"frameW": 32, "frameH": 32,
               "counts": {**{f"{a}_{d}": 4 for a in ("idle", "run") for d in DIRS}, "sleep": 4, "play": 4},
               "idleMs": 300, "runMs": 150, "sleepMs": 700, "playMs": 160}

for key, (base, hue, sat, val, off) in VARIANTS.items():
    sheets[key] = recolor(sheets[base], hue, sat, val, off)
    meta[key] = dict(meta[base])

for key, sheet in sheets.items():
    sheet.save(OUT / f"{key}.png")
META.write_text(json.dumps(meta, indent=1) + "\n")
print("wrote", len(sheets), "sheets to", OUT)
