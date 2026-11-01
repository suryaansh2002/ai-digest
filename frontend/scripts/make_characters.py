"""Builds the four playable characters (2 guys, 2 girls; a blonde and a brunette of each) from the
LimeZu free characters in art/raw/ (git-ignored) by recolouring hair, and a top for the 2nd girl.
Run from frontend/:  python3 -I scripts/make_characters.py
LimeZu free pack licence: editing is allowed for non-commercial use only (see docs/ASSETS.md).
Outputs public/assets/limezu/characters/<File>_{idle_anim,run}.png (384x32: 24 frames of 16x32)."""
from pathlib import Path
from PIL import Image

RAW = Path(__file__).resolve().parents[2] / "art/raw/limezu-modern-interiors-free/Modern tiles_Free/Characters_free"
OUT = Path(__file__).resolve().parents[1] / "public/assets/limezu/characters"
OUT.mkdir(parents=True, exist_ok=True)

BLONDE = [(246, 222, 138), (232, 196, 98), (214, 172, 78), (188, 142, 58)]   # light -> dark
BRUNETTE = [(150, 106, 76), (122, 80, 56), (94, 60, 42), (68, 44, 34)]

# The hair colours of each source sheet (found by listing the colours in its head rows).
HAIR = {
    "Alex": [(186, 141, 94), (149, 115, 80), (141, 112, 81), (138, 101, 82)],
    "Amelia": [(186, 141, 94), (149, 115, 80), (141, 112, 81), (138, 101, 82)],
    "Bob": [(113, 107, 110), (93, 88, 95), (85, 81, 87)],
}
BLUE_TOP = {(168, 83, 119): (62, 104, 168), (185, 93, 114): (88, 132, 196)}  # Amelia's pink top -> blue

# (output file, source, hair ramp, extra colour swaps)
CHARACTERS = [
    ("GuyBlonde", "Alex", BLONDE, {}),
    ("GuyBrunette", "Bob", BRUNETTE, {}),
    ("GirlBlonde", "Amelia", BLONDE, {}),
    ("GirlBrunette", "Amelia", BRUNETTE, BLUE_TOP),
]


def lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def hair_map(src, ramp):
    """Lightest source colour -> lightest ramp colour, and so on, so the shading survives."""
    cols = sorted(HAIR[src], key=lum, reverse=True)
    n = len(cols)
    return {c: ramp[round(i * (len(ramp) - 1) / (n - 1))] for i, c in enumerate(cols)}


for out_name, src, ramp, extra in CHARACTERS:
    mapping = {**hair_map(src, ramp), **extra}
    for kind in ("idle_anim", "run"):
        im = Image.open(RAW / f"{src}_{kind}_16x16.png").convert("RGBA")
        px = im.load()
        for y in range(im.height):
            for x in range(im.width):
                r, g, b, a = px[x, y]
                if a and (r, g, b) in mapping:
                    px[x, y] = (*mapping[(r, g, b)], a)
        im.save(OUT / f"{out_name}_{kind}.png")
print("wrote", len(CHARACTERS) * 2, "sheets to", OUT)
