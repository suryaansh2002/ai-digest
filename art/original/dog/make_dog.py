#!/usr/bin/env python3
"""
Original pixel-art puppy sprite sheet generator (Pillow only).

Run:  python make_dog.py
Out:  dog.png          128x256 RGBA sheet, 8 rows x 4 cols of 32x32 frames
      dog_preview.png  4x nearest-neighbour preview on grey with a faint grid

Rows (top to bottom):
  0 idle_front  1 idle_left  2 idle_right  3 idle_back
  4 run_front   5 run_left   6 run_right   7 run_back
"""
import sys
from PIL import Image, ImageDraw

# --------------------------------------------------------------------------
# PALETTE  (edit here to recolour; every pixel in the sheet uses only these)
# Light comes from the top-left: HI = lit edge, base = body, SH = shaded edge.
# --------------------------------------------------------------------------
PALETTE = {
    "OUTLINE":  (58, 36, 40),      # dark brown-plum, not pure black
    "FUR_HI":   (240, 190, 104),   # golden fur, lit
    "FUR":      (214, 148, 72),    # golden fur, base
    "FUR_SH":   (170, 106, 52),    # golden fur, shaded (also far legs)
    "EAR":      (140, 86, 48),     # darker ears
    "EAR_SH":   (106, 62, 40),     # ear shade
    "CREAM":    (252, 236, 204),   # muzzle / belly / paws / tail tip
    "CREAM_SH": (226, 196, 156),   # cream shade
    "DARK":     (40, 28, 36),      # nose + eyes
    "WHITE":    (255, 255, 255),   # eye sparkle
    "TONGUE":   (236, 110, 128),   # tongue
}
OUT, HI, FUR, SH = "OUTLINE", "FUR_HI", "FUR", "FUR_SH"
EAR, EAR_SH = "EAR", "EAR_SH"
CRM, CRM_SH = "CREAM", "CREAM_SH"
DARK, WHITE, TONGUE = "DARK", "WHITE", "TONGUE"

# --------------------------------------------------------------------------
# SHEET LAYOUT
# --------------------------------------------------------------------------
FRAME = 32
COLS, ROWS = 4, 8
GROUND = 29            # last fill row of the feet (outline lands on row 30)
ROW_NAMES = ["idle_front", "idle_left", "idle_right", "idle_back",
             "run_front", "run_left", "run_right", "run_back"]

# --------------------------------------------------------------------------
# ANIMATION TABLES  (one entry per frame 0..3; every list loops cleanly)
# Tweak these to change timing / motion without touching the drawing code.
# --------------------------------------------------------------------------
IDLE_BREATH = [0, 1, 1, 0]        # 1 = chest/head 1px higher
IDLE_TAIL_SIDE = [1, 0, 1, 2]     # side tail pose: 0 up, 1 mid, 2 down
IDLE_TAIL_SWAY = [0, 2, 0, -2]    # front/back tail sway in px
IDLE_BLINK = [0, 0, 0, 1]         # 1 = eyes closed

RUN_BOB = [0, 1, 0, 1]            # 1 = whole body 1px higher
RUN_TAIL_SIDE = [0, 1, 2, 1]
RUN_TAIL_SWAY = [-2, 0, 2, 0]
RUN_EAR_SHEAR = [1, 2, 1, 2]      # side view: ears streaming backwards
RUN_EAR_DY = [1, 0, 1, 0]         # front/back view: ears bounce against bob
# side view legs: (x shift of the paw, lift in px). Diagonal pairs.
RUN_LEG_A = [(-3, 0), (0, 0), (3, 0), (0, 2)]   # front-near + back-far
RUN_LEG_B = [(3, 0), (0, 2), (-3, 0), (0, 0)]   # front-far + back-near
# front/back view legs: lift of (left, right) leg
RUN_LEG_FB = [(0, 2), (0, 1), (2, 0), (1, 0)]


# --------------------------------------------------------------------------
# TINY DRAWING TOOLKIT
# --------------------------------------------------------------------------
def rect(x0, y0, x1, y1):
    return {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}


def ell(cx, cy, rx, ry):
    """Hard-edged ellipse mask (pixel centres at integer coordinates)."""
    return {(x, y)
            for x in range(int(cx - rx) - 1, int(cx + rx) + 2)
            for y in range(int(cy - ry) - 1, int(cy + ry) + 2)
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0}


def shift(mask, dx, dy):
    return {(x + dx, y + dy) for x, y in mask}


class Frame:
    """A 32x32 canvas of palette *names* (None = transparent)."""

    def __init__(self):
        self.p = {}

    def put(self, x, y, c):
        if 0 <= x < FRAME and 0 <= y < FRAME:
            self.p[(x, y)] = c

    def paint(self, mask, base, hi=None, sh=None):
        """Fill a mask; light from top-left: lit edges get `hi`, shaded `sh`."""
        for (x, y) in mask:
            lit = ((x, y - 1) not in mask) + ((x - 1, y) not in mask)
            dim = ((x, y + 1) not in mask) + ((x + 1, y) not in mask)
            c = base
            if lit > dim and hi:
                c = hi
            elif dim > lit and sh:
                c = sh
            self.put(x, y, c)

    def edge(self, mask, color):
        """Draw a 1px line around `mask` onto pixels that already exist."""
        for (x, y) in mask:
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n not in mask and n in self.p:
                    self.put(n[0], n[1], color)

    def pixels(self, pts, color):
        for (x, y) in pts:
            self.put(x, y, color)

    def outline(self):
        """Add the dark outline around everything drawn so far."""
        ring = set()
        for (x, y) in self.p:
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n not in self.p:
                    ring.add(n)
        for (x, y) in ring:
            self.put(x, y, OUT)

    def to_image(self):
        im = Image.new("RGBA", (FRAME, FRAME), (0, 0, 0, 0))
        for (x, y), name in self.p.items():
            im.putpixel((x, y), PALETTE[name] + (255,))
        return im


# --------------------------------------------------------------------------
# SHARED PARTS
# --------------------------------------------------------------------------
def draw_leg(f, hx, top, foot, dx=0, w=3, far=False):
    """Leg from hip row `top` to paw row `foot`, leaning `dx` px at the paw.
    Bottom two rows are a cream paw/sock."""
    fur, paw = set(), set()
    n = max(foot - top, 1)
    for y in range(top, foot + 1):
        off = round(dx * (y - top) / n)
        row = {(x + off, y) for x in range(hx, hx + w)}
        (paw if y >= foot - 1 else fur).update(row)
    if far:
        f.paint(fur, SH, FUR, EAR)
        f.paint(paw, CRM_SH)
    else:
        f.paint(fur, FUR, HI, SH)
        f.paint(paw, CRM, CRM, CRM_SH)


def draw_tail(f, squares, dy=0, tail_light=False):
    """Tail made of 2x2 squares given by top-left points, cream tip."""
    mask = set()
    for (x, y) in squares:
        mask |= rect(x, y + dy, x + 1, y + dy + 1)
    f.paint(mask, HI if tail_light else FUR, HI, SH)
    x, y = squares[-1]
    f.paint(rect(x, y + dy, x + 1, y + dy + 1), CRM, CRM, CRM_SH)
    return mask


# --------------------------------------------------------------------------
# SIDE VIEW (faces LEFT; the right row is a mirror of this)
# --------------------------------------------------------------------------
TAIL_SIDE_POSES = [
    [(25, 17), (26, 15), (27, 13), (27, 11), (26, 10)],   # 0 up (curl)
    [(25, 17), (26, 16), (27, 15), (28, 14)],             # 1 mid
    [(25, 18), (26, 19), (27, 21), (27, 23), (27, 25)],   # 2 down
]


def draw_left(i, run):
    f = Frame()
    if run:
        dy, br = -RUN_BOB[i], 0
        tail, shear, blink = RUN_TAIL_SIDE[i], RUN_EAR_SHEAR[i], 0
        a, b = RUN_LEG_A[i], RUN_LEG_B[i]
    else:
        dy, br = 0, IDLE_BREATH[i]
        tail, shear, blink = IDLE_TAIL_SIDE[i], 0, IDLE_BLINK[i]
        a = b = (0, 0)
    hy = dy - br                       # head offset
    hip = 21 + dy

    # far legs (behind body)
    draw_leg(f, 16, hip, GROUND - b[1], b[0], far=True)   # front-far (pair B)
    draw_leg(f, 20, hip, GROUND - a[1], a[0], far=True)   # back-far  (pair A)

    # tail
    draw_tail(f, TAIL_SIDE_POSES[tail], dy)

    # body + belly
    body = ell(19, 19.5 + dy - br / 2, 7.6, 5.0 + br / 2)
    f.paint(body, FUR, HI, SH)
    ybot = max(y for _, y in body)
    belly = {p for p in body if p[1] >= ybot - 1 and 14 <= p[0] <= 23}
    f.paint(belly, CRM, CRM, CRM_SH)

    # near legs
    draw_leg(f, 12, hip, GROUND - a[1], a[0])             # front-near (pair A)
    draw_leg(f, 24, hip, GROUND - b[1], b[0])             # back-near  (pair B)

    # head
    head = ell(9, 15 + hy, 5.7, 5.6)
    f.paint(head, FUR, HI, SH)
    muzzle = ell(5.5, 17.5 + hy, 3.3, 2.6)
    f.paint(muzzle, CRM, CRM, CRM_SH)
    # ear (floppy, hangs from the back of the head; lower half streams back)
    ear = {(x + (shear if y > 15 + hy else 0), y)
           for (x, y) in ell(12.5, 15.5 + hy, 2.6, 5.2)}
    f.paint(ear, EAR, SH, EAR_SH)
    # nose, mouth, eye
    f.pixels(rect(3, 16 + hy, 4, 17 + hy), DARK)
    if run:
        f.pixels(rect(5, 19 + hy, 6, 20 + hy), TONGUE)
    else:
        f.pixels([(5, 19 + hy), (6, 19 + hy)], DARK)
    if blink:
        f.pixels([(7, 14 + hy), (8, 14 + hy)], DARK)
    else:
        f.pixels(rect(7, 13 + hy, 8, 14 + hy), DARK)
        f.put(7, 13 + hy, WHITE)
    f.outline()
    return f.to_image()


# --------------------------------------------------------------------------
# FRONT VIEW (faces the camera)
# --------------------------------------------------------------------------
TAIL_FRONT_BASE = [(21, 24), (22, 23), (23, 22), (24, 21)]


def draw_front(i, run):
    f = Frame()
    if run:
        dy, br = -RUN_BOB[i], 0
        lift_l, lift_r = RUN_LEG_FB[i]
        ear_dy, blink = RUN_EAR_DY[i], 0
        sway = RUN_TAIL_SWAY[i]
    else:
        dy, br = 0, IDLE_BREATH[i]
        lift_l = lift_r = 0
        ear_dy, blink = 0, IDLE_BLINK[i]
        sway = IDLE_TAIL_SWAY[i]
    hy = dy - br
    hip = 23 + dy

    # tail peeks out on the dog's left (screen right), wagging up/down
    tail_pts = [(21, 24), (22, 23 - sway // 2), (23, 22 - sway), (24, 21 - sway)]
    tail_pts = [(x, y + dy) for x, y in tail_pts]
    draw_tail(f, tail_pts, 0)

    # body, chest
    body = ell(15.5, 23 + dy - br / 2, 6.2, 4.5 + br / 2)
    f.paint(body, FUR, HI, SH)
    f.paint(ell(15.5, 23.5 + dy - br / 2, 3.2, 3.6 + br / 2), CRM, CRM, CRM_SH)

    # legs
    draw_leg(f, 10, hip, GROUND - lift_l, 0, w=4)
    draw_leg(f, 18, hip, GROUND - lift_r, 0, w=4)

    # head
    head = ell(15.5, 12.5 + hy, 8.2, 6.8)
    f.paint(head, FUR, HI, SH)
    f.paint(ell(15.5, 16.5 + hy, 4.0, 2.8), CRM, CRM, CRM_SH)
    # ears flop over the sides of the head
    f.paint(ell(7.4, 13.5 + hy + ear_dy, 2.6, 5.2), EAR, SH, EAR_SH)
    f.paint(ell(23.6, 13.5 + hy + ear_dy, 2.6, 5.2), EAR, SH, EAR_SH)
    # nose + mouth
    f.pixels(rect(14, 15 + hy, 17, 15 + hy), DARK)
    f.pixels(rect(15, 16 + hy, 16, 16 + hy), DARK)
    if run:
        f.pixels(rect(15, 17 + hy, 16, 19 + hy), TONGUE)
        f.pixels([(14, 17 + hy), (17, 17 + hy)], DARK)
    else:
        f.pixels([(14, 17 + hy), (15, 18 + hy), (16, 18 + hy), (17, 17 + hy)], DARK)
    # eyes
    for ex in (11, 19):
        if blink:
            f.pixels([(ex, 12 + hy), (ex + 1, 12 + hy)], DARK)
        else:
            f.pixels(rect(ex, 11 + hy, ex + 1, 13 + hy), DARK)
            f.put(ex, 11 + hy, WHITE)
    f.outline()
    return f.to_image()


# --------------------------------------------------------------------------
# BACK VIEW (faces away)
# --------------------------------------------------------------------------
def draw_back(i, run):
    f = Frame()
    if run:
        dy, br = -RUN_BOB[i], 0
        lift_l, lift_r = RUN_LEG_FB[i]
        ear_dy, sway = RUN_EAR_DY[i], RUN_TAIL_SWAY[i]
    else:
        dy, br = 0, IDLE_BREATH[i]
        lift_l = lift_r = 0
        ear_dy, sway = 0, IDLE_TAIL_SWAY[i]
    hy = dy - br
    hip = 23 + dy

    # hind legs
    draw_leg(f, 9, hip, GROUND - lift_l, 0, w=4)
    draw_leg(f, 19, hip, GROUND - lift_r, 0, w=4)

    # body (rump), head, ears
    body = ell(15.5, 22 + dy - br / 2, 7.2, 5.5 + br / 2)
    f.paint(body, FUR, HI, SH)
    head = ell(15.5, 12.5 + hy, 8.0, 6.6)
    f.paint(head, FUR, HI, SH)
    f.paint(ell(7.4, 13.5 + hy + ear_dy, 2.6, 5.2), EAR, SH, EAR_SH)
    f.paint(ell(23.6, 13.5 + hy + ear_dy, 2.6, 5.2), EAR, SH, EAR_SH)

    # tail curls up over the rump and wags left/right; drawn last (nearest)
    squares = [(15 + round(sway * k / 4), 25 - 2 * k + dy) for k in range(5)]
    tmask = set()
    for (x, y) in squares:
        tmask |= rect(x, y, x + 1, y + 1)
    f.edge(tmask, OUT)
    draw_tail(f, squares, 0)
    f.outline()
    return f.to_image()


# --------------------------------------------------------------------------
# SHEET ASSEMBLY
# --------------------------------------------------------------------------
def mirror(im):
    return im.transpose(Image.FLIP_LEFT_RIGHT)


def build_sheet():
    sheet = Image.new("RGBA", (FRAME * COLS, FRAME * ROWS), (0, 0, 0, 0))
    for run in (False, True):
        base = 4 if run else 0
        for i in range(COLS):
            left = draw_left(i, run)
            frames = {
                0: draw_front(i, run),
                1: left,
                2: mirror(left),          # right = true mirror of left
                3: draw_back(i, run),
            }
            for r, im in frames.items():
                sheet.paste(im, (i * FRAME, (base + r) * FRAME))
    return sheet


def build_preview(sheet, scale=4):
    big = sheet.resize((sheet.width * scale, sheet.height * scale), Image.NEAREST)
    bg = Image.new("RGBA", big.size, (96, 96, 104, 255))
    d = ImageDraw.Draw(bg)
    for x in range(0, big.width + 1, scale):        # faint pixel grid
        d.line([(x, 0), (x, big.height)], fill=(104, 104, 112, 255))
    for y in range(0, big.height + 1, scale):
        d.line([(0, y), (big.width, y)], fill=(104, 104, 112, 255))
    step = FRAME * scale                              # frame borders
    for x in range(0, big.width + 1, step):
        d.line([(x, 0), (x, big.height)], fill=(140, 140, 150, 255))
    for y in range(0, big.height + 1, step):
        d.line([(0, y), (big.width, y)], fill=(140, 140, 150, 255))
    bg.alpha_composite(big)
    return bg


# --------------------------------------------------------------------------
# SELF-CHECK  (runs automatically; prints a report)
# --------------------------------------------------------------------------
def verify(sheet):
    ok = True

    def check(cond, msg):
        nonlocal ok
        print(("PASS  " if cond else "FAIL  ") + msg)
        ok &= bool(cond)

    check(sheet.size == (128, 256) and sheet.mode == "RGBA",
          f"sheet is {sheet.size[0]}x{sheet.size[1]} RGBA")
    px = sheet.load()
    alphas = {px[x, y][3] for x in range(sheet.width) for y in range(sheet.height)}
    check(alphas <= {0, 255}, f"alpha values only {sorted(alphas)}")
    cols = {px[x, y][:3] for x in range(sheet.width) for y in range(sheet.height)
            if px[x, y][3]}
    check(cols <= set(PALETTE.values()) and len(cols) <= 12,
          f"{len(cols)} colours used, all from PALETTE")

    def frame(r, c):
        return sheet.crop((c * FRAME, r * FRAME, (c + 1) * FRAME, (r + 1) * FRAME))

    def opaque(im):
        p = im.load()
        return {(x, y) for x in range(FRAME) for y in range(FRAME) if p[x, y][3]}

    feet, bad_margin, bad_cc = set(), [], []
    for r in range(ROWS):
        for c in range(COLS):
            s = opaque(frame(r, c))
            xs, ys = [p[0] for p in s], [p[1] for p in s]
            feet.add(max(ys))
            if min(xs) < 1 or min(ys) < 1 or max(xs) > 30 or max(ys) > 30:
                bad_margin.append((r, c))
            seen, comps = set(), 0           # 8-connected components
            for p in s:
                if p in seen:
                    continue
                comps += 1
                stack = [p]
                seen.add(p)
                while stack:
                    x, y = stack.pop()
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            n = (x + dx, y + dy)
                            if n in s and n not in seen:
                                seen.add(n)
                                stack.append(n)
            if comps != 1:
                bad_cc.append((r, c, comps))
    check(len(feet) == 1, f"feet/lowest row identical in all 32 frames: {sorted(feet)}")
    check(not bad_margin, "every frame keeps >=1px transparent margin"
          + (f"  (violations: {bad_margin})" if bad_margin else ""))
    check(not bad_cc, "no stray pixels: each frame is ONE connected shape"
          + (f"  (violations: {bad_cc})" if bad_cc else ""))

    # right rows are exact mirrors of left rows
    mir = all(list(mirror(frame(1 + 4 * k, c)).get_flattened_data()) ==
              list(frame(2 + 4 * k, c).get_flattened_data())
              for k in range(2) for c in range(COLS))
    check(mir, "right rows are exact mirrors of left rows")

    # loops: all 4 frames distinct, and the wrap step (3->0) is no bigger
    # than 110% of the largest in-loop step, so nothing "pops" when it repeats
    for r in range(ROWS):
        sets = [opaque(frame(r, c)) | set() for c in range(COLS)]
        imgs = [list(frame(r, c).get_flattened_data()) for c in range(COLS)]
        diff = lambda a, b: sum(1 for u, v in zip(imgs[a], imgs[b]) if u != v)
        steps = [diff(c, (c + 1) % COLS) for c in range(COLS)]
        distinct = len({tuple(m) for m in imgs}) == COLS
        seamless = distinct and steps[3] <= 1.10 * max(steps[:3])
        check(seamless, f"{ROW_NAMES[r]:<11} loop: step diffs (px) "
              f"0>1={steps[0]} 1>2={steps[1]} 2>3={steps[2]} 3>0={steps[3]}")
    print("\nALL CHECKS PASSED" if ok else "\nSOME CHECKS FAILED")
    return ok


if __name__ == "__main__":
    sheet = build_sheet()
    sheet.save("dog.png")
    build_preview(sheet).save("dog_preview.png")
    print("wrote dog.png (128x256) and dog_preview.png\n")
    verify(sheet)
