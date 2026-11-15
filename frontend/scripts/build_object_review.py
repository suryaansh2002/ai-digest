"""Reproducible #22 candidates; writes review files only, never production assets.

Use art/raw/.venv-art/Scripts/python.exe after export_object_review.ts.
No network, browser, server, dotenv or speaker access. --check compares in memory.
"""

import argparse
import base64
import hashlib
import io
import json
import math
import struct
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, __version__

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/issue-22/phase-1"
CONFIG = ROOT / "frontend/art/interactive-objects-review.json"
TEMPLATE = ROOT / "frontend/art/interactive-objects-review.html"
INK, WOOD, LIGHT, BG = "#473548", "#a36c57", "#dfae7e", "#f4edfa"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def png(image):
    stream = io.BytesIO()
    image.save(stream, format="PNG", optimize=True)
    return stream.getvalue()


def uri(data, kind="image/png"):
    return f"data:{kind};base64," + base64.b64encode(data).decode()


def original(key, frame=0, on=False, media=0):
    """Native, front-facing code drawings. No bitmap quarter-turns or source art."""
    image = Image.new("RGBA", (48, 44))
    d = ImageDraw.Draw(image)
    if key == "tv":
        d.rectangle((5, 5, 42, 35), fill=INK)
        d.rectangle((6, 6, 41, 34), fill=WOOD)
        d.rectangle((9, 9, 35, 28), fill="#26344c")
        d.rectangle((10, 10, 34, 27), fill="#32425a")
        for y in (13, 19, 25):
            d.rectangle((38, y, 39, y + 1), fill=LIGHT)
        d.rectangle((8, 36, 11, 39), fill=INK)
        d.rectangle((36, 36, 39, 39), fill=INK)
        if on:
            if media == 0:  # An original aquarium, not footage.
                d.rectangle((10, 10, 34, 27), fill="#427b92")
                d.rectangle((10, 25, 34, 27), fill="#c5af7d")
                for x in (13, 30):
                    d.line((x, 25, x + (frame % 2), 18), fill="#77b899", width=2)
                x = 17 + frame * 2
                d.rectangle((x, 16, x + 4, 18), fill="#f5be78")
                d.point((x + 4, 16), fill=INK)
                d.line((x - 2, 15, x - 2, 19), fill="#ef9d6d")
            elif media == 1:
                d.rectangle((10, 10, 34, 27), fill="#b7ccd4")
                d.rectangle((27, 12, 30, 15), fill="#ffe3a6")
                d.polygon([(10, 27), (20, 16), (29, 27)], fill="#73978e")
                d.polygon([(22, 27), (30, 19), (34, 25), (34, 27)], fill="#8dad94")
                d.line((12 + frame, 13, 17 + frame, 13), fill="#e7edf0", width=2)
            else:
                d.rectangle((10, 10, 34, 27), fill="#9b87aa")
                d.rectangle((13, 13, 19, 16), fill="#e4bb9d")
                d.rectangle((14, 17, 18, 24), fill="#6c8b9d")
                d.rectangle((23, 19, 31, 23), fill="#d0aaa2")
                d.line((25, 17 - frame % 2, 27, 17 - frame % 2), fill="#f8e7c8")
    elif key == "record_player":
        d.rectangle((5, 17, 42, 36), fill=INK)
        d.rectangle((6, 18, 41, 34), fill=WOOD)
        d.polygon([(5, 17), (11, 9), (38, 9), (42, 17)], fill=LIGHT)
        d.ellipse((14, 10, 30, 18), fill="#343646")
        d.ellipse((20, 12, 25, 16), fill="#d08b9c")
        d.point((22 + (frame % 3 if on else 0), 13), fill="#ffe7b9")
        d.line((36, 11, 31 if on else 36, 16), fill=INK, width=2)
        d.rectangle((10, 23, 24, 29), fill="#79513f")
        d.rectangle((30, 25, 35, 27), fill="#d4ab79")
        d.rectangle((8, 37, 11, 40), fill=INK)
        d.rectangle((36, 37, 39, 40), fill=INK)
    elif key == "piano":
        d.rectangle((2, 6, 45, 36), fill=INK)
        d.rectangle((3, 7, 44, 34), fill=WOOD)
        d.rectangle((6, 10, 41, 21), fill="#885c4e")
        d.line((7, 11, 40, 11), fill=LIGHT)
        d.rectangle((4, 24, 43, 31), fill="#f1dec4")
        for x in range(8, 43, 4):
            d.line((x, 24, x, 31), fill="#ac9684")
        for x in (7, 11, 19, 23, 27, 35, 39):
            d.rectangle((x, 24, x + 1, 27), fill=INK)
        if on:
            d.rectangle((13 + frame * 4, 29, 15 + frame * 4, 31), fill="#e8b573")
        d.rectangle((4, 35, 7, 40), fill=INK)
        d.rectangle((40, 35, 43, 40), fill=INK)
    else:
        raise ValueError(f"Unknown original object: {key}")
    return image


def scene(sprite, key, config, frame=0, on=False, flipped=False):
    image = Image.new("RGBA", (128, 96), BG)
    d = ImageDraw.Draw(image)
    d.rectangle((0, 0, 127, 35), fill="#ded0df")
    d.line((0, 35, 127, 35), fill="#bcaabc", width=2)
    for y in range(39, 96, 16):
        d.line((0, y, 127, y), fill="#e5dce8")
    x, y = 82 - sprite.width // 2, 79 - sprite.height
    lamp = config["lamps"].get(key)
    if on and (lamp or key in ("fireplace", "tv")):
        anchor = lamp["anchor"] if lamp else [sprite.width // 2, sprite.height // 2]
        if flipped:
            anchor = [sprite.width - 1 - anchor[0], anchor[1]]
        colour = (
            lamp["colour"] if lamp else ("#ffbb7f" if key == "fireplace" else "#b4dbe2")
        )
        glow = Image.new("RGBA", image.size)
        gd = ImageDraw.Draw(glow)
        rgb = tuple(bytes.fromhex(colour[1:]))
        radius = lamp["radius"] if lamp else 28
        for scale, alpha in [(1, 28), (0.8, 40), (0.55, 60), (0.3, 82)]:
            r = round(radius * scale)
            cx, cy = x + anchor[0], y + anchor[1]
            gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*rgb, alpha))
        image = Image.alpha_composite(image, glow)
    image.alpha_composite(ImageOps.mirror(sprite) if flipped else sprite, (x, y))
    d = ImageDraw.Draw(image)
    if lamp and on:
        d.ellipse(
            (
                x + anchor[0] - 2,
                y + anchor[1] - 1,
                x + anchor[0] + 2,
                y + anchor[1] + 1,
            ),
            fill=lamp["colour"],
        )
    if key == "fireplace":
        cx = x + sprite.width // 2
        # The source already has painted fire. Extinguish it in OFF, not just the glow.
        d.rectangle((cx - 5, y + 26, cx + 5, y + 35), fill="#543845")
        d.line((cx - 4, y + 35, cx + 4, y + 35), fill="#805442", width=2)
        if on:
            d.polygon(
                [
                    (cx - 5, y + 34),
                    (cx - 3, y + 28 - frame % 2),
                    (cx, y + 31),
                    (cx + 3, y + 26 + frame % 2),
                    (cx + 5, y + 34),
                ],
                fill="#dc9062",
            )
            d.polygon(
                [(cx - 2, y + 34), (cx, y + 29), (cx + 2, y + 34)], fill="#ffe1a0"
            )
    return image


def samples(kind, rate=16000, seconds=8):
    """Original note recipes. No sample packs or recordings; deterministic PCM."""
    melodies = {
        "calm": [60, 64, 67, 71, 69, 67, 64, 62],
        "playful": [72, 76, 79, 76, 74, 77, 81, 79, 76, 72, 74, 67, 72, 76, 74, 72],
        "evening": [57, 60, 64, 67, 65, 64, 60, 59],
        "piano_c": [60],
        "piano_e": [64],
        "piano_g": [67],
        "switch": [84, 72],
    }
    notes = melodies[kind]
    count = round(rate * seconds)
    pcm = [0.0] * count
    step = seconds / len(notes)
    for index, midi in enumerate(notes):
        frequency = 440 * 2 ** ((midi - 69) / 12)
        start = round(index * step * rate)
        duration = min(step * 1.4, seconds - index * step)
        for j in range(min(round(duration * rate), count - start)):
            t = j / rate
            attack = min(1, t / 0.012)
            release = min(1, (duration - t) / 0.04)
            decay = math.exp(-t * (5 if kind == "playful" else 3))
            harmonics = math.sin(2 * math.pi * frequency * t)
            harmonics += 0.22 * math.sin(4 * math.pi * frequency * t)
            pcm[start + j] += harmonics * attack * release * decay
    peak = max(abs(x) for x in pcm)
    pcm = [x / peak * 0.65 for x in pcm]
    pcm[0] = pcm[-1] = 0.0  # Defined loop boundary; no discontinuous DC jump.
    return pcm


def audio(kind, rate, seconds):
    pcm = samples(kind, rate, seconds)
    stream = io.BytesIO()
    with wave.open(stream, "wb") as target:
        target.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        target.writeframes(b"".join(struct.pack("<h", round(x * 32767)) for x in pcm))
    return stream.getvalue(), {
        "seconds": seconds,
        "peak": round(max(map(abs, pcm)), 4),
        "rms": round(math.sqrt(sum(x * x for x in pcm) / len(pcm)), 4),
    }


def build():
    if __version__ != "13.0.0":
        raise ValueError("Use the existing art/raw/.venv-art interpreter (Pillow 13)")
    config = json.loads(CONFIG.read_text())
    audit_bytes = (OUT / "catalogue.json").read_bytes()
    audit = json.loads(audit_bytes)
    for path, expected in audit["inputs"].items():
        if digest((ROOT / path).read_bytes()) != expected:
            raise ValueError(f"Stale audit: {path}; rerun export_object_review.ts")
    recipe = json.loads((ROOT / "frontend/art/room-furniture.json").read_text())
    sources = {
        x["key"]: x.get("source", "composition; see room recipe")
        for x in recipe["items"]
    }
    cards, output = [], {}
    originals = {x["key"]: x for x in config["new_objects"]}
    low, high = audit["furnitureBand"]
    if any(not low <= item["price"] <= high for item in originals.values()):
        raise ValueError("Proposed price outside the current economy band")
    for item in audit["items"] + list(originals.values()):
        key = item["key"]
        existing = key not in originals
        if existing:
            if any(view["rotation"] != 0 for view in item["views"]):
                raise ValueError(
                    f"New native views need explicit review support: {key}"
                )
            view = item["views"][0]
            r = view["sprite"]
            with Image.open(ROOT / view["path"]) as sheet:
                sprite = sheet.convert("RGBA").crop(
                    (r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"])
                )
            if key in config["lamps"]:
                ax, ay = config["lamps"][key]["anchor"]
                if not (0 <= ax < sprite.width and 0 <= ay < sprite.height):
                    raise ValueError(f"Invalid glow anchor: {key}")
        options = item.get("options", [])
        card = {
            "key": key,
            "name": item["name"],
            "price": item["price"],
            "existing": existing,
            "options": options,
            "views": item.get(
                "views",
                [{"rotation": 0, "flipped": False}, {"rotation": 0, "flipped": True}],
            ),
            "source": sources.get(key, "limezu-free" if existing else "original-code"),
            "images": {},
        }
        for flipped in (False, True):
            variants = []
            for media in range(max(1, len(options))):
                frames = []
                for frame in range(4):
                    art = sprite if existing else original(key, frame, True, media)
                    frames.append(
                        uri(png(scene(art, key, config, frame, True, flipped)))
                    )
                off = sprite if existing else original(key)
                variants.append(
                    {
                        "off": uri(
                            png(scene(off, key, config, on=False, flipped=flipped))
                        ),
                        "on": frames,
                    }
                )
            card["images"][str(flipped).lower()] = variants
        cards.append(card)
    characters = []
    for character in audit["characters"]:
        layout = character["layout"]
        with Image.open(ROOT / character["path"]) as sheet:
            index = 3 * layout["framesPerDirection"]  # down-facing first frame
            columns = sheet.width // layout["width"]
            x, y = (
                index % columns * layout["width"],
                index // columns * layout["height"],
            )
            frame = sheet.convert("RGBA").crop(
                (x, y, x + layout["width"], y + layout["height"])
            )
            if not frame.getbbox():
                raise ValueError(f"Empty character frame: {character['name']}")
        characters.append(
            {
                "name": character["name"],
                "family": character["family"],
                "image": uri(png(frame)),
            }
        )
    tracks = []
    for kind in (
        "calm",
        "playful",
        "evening",
        "piano_c",
        "piano_e",
        "piano_g",
        "switch",
    ):
        seconds = (
            config["limits"]["music_seconds"]
            if kind in ("calm", "playful", "evening")
            else (0.12 if kind == "switch" else 0.8)
        )
        wav, levels = audio(kind, config["limits"]["sample_rate"], seconds)
        output[f"audio/{kind}.wav"] = wav
        tracks.append(
            {
                "key": kind,
                "url": uri(wav, "audio/wav"),
                "bytes": len(wav),
                "sha256": digest(wav),
                **levels,
            }
        )
    if sum(x["bytes"] for x in tracks) > config["limits"]["total_wav_bytes"]:
        raise ValueError("Review audio exceeds approved candidate budget")
    payload = {"items": cards, "characters": characters, "audio": tracks}
    page = TEMPLATE.read_text(encoding="utf-8").replace(
        "__REVIEW_DATA__", json.dumps(payload).replace("<", "\\u003c")
    )
    output["index.html"] = page.encode()
    board = Image.new("RGB", (1120, 650), BG)
    bd = ImageDraw.Draw(board)
    font = ImageFont.load_default(size=15)
    bd.text(
        (20, 14),
        "POCKET HOME / OBJECT REVIEW 01",
        fill=INK,
        font=ImageFont.load_default(size=22),
    )
    bd.text(
        (20, 47),
        "Candidates only. OFF / ON pairs; both character families. Open index.html for sound and animation.",
        fill=INK,
        font=font,
    )
    for index, card in enumerate(cards):
        x, y = 16 + index % 5 * 220, 86 + index // 5 * 192
        bd.rounded_rectangle((x, y, x + 210, y + 181), radius=8, fill="white")
        bd.text(
            (x + 8, y + 8), card["name"], fill=INK, font=ImageFont.load_default(size=12)
        )
        for side, field in enumerate(("off", "on")):
            value = card["images"]["false"][0][field]
            image = Image.open(
                io.BytesIO(
                    base64.b64decode(
                        (value[0] if isinstance(value, list) else value).split(",")[1]
                    )
                )
            ).convert("RGBA")
            for c, cx in ((characters[0], 13), (characters[4], 37)):
                avatar = Image.open(
                    io.BytesIO(base64.b64decode(c["image"].split(",")[1]))
                )
                image.alpha_composite(avatar, (cx, 79 - avatar.height))
            image = image.resize((100, 75), Image.Resampling.NEAREST)
            board.paste(image.convert("RGB"), (x + 5 + side * 103, y + 37))
            bd.text((x + 12 + side * 103, y + 119), field.upper(), fill=INK, font=font)
        note = "Existing price" if card["existing"] else "PROPOSED price"
        bd.text(
            (x + 8, y + 152),
            f"{note}: {card['price']} coins",
            fill=INK,
            font=ImageFont.load_default(size=12),
        )
    bd.text(
        (20, 488),
        "TV: aquarium / cosy scenery / fictional programme",
        fill=INK,
        font=font,
    )
    bd.text(
        (20, 516),
        "Music: Calm / Playful / Evening | 30% starting volume | only plays after a click",
        fill=INK,
        font=font,
    )
    bd.text(
        (20, 546),
        "Native front + flip candidates. Extra directions need native art. No production furniture changes.",
        fill=INK,
        font=font,
    )
    bd.text(
        (20, 576),
        "Review: glow strength, pixel style, channel loops, music, control wording and proposed prices.",
        fill=INK,
        font=font,
    )
    output["overview.png"] = png(board)
    channels = Image.new("RGB", (640, 470), BG)
    cd = ImageDraw.Draw(channels)
    cd.text(
        (16, 8),
        "Three original TV loops / four native frames each",
        fill=INK,
        font=font,
    )
    for media, name in enumerate(("Aquarium", "Cosy scenery", "Fictional programme")):
        cd.text(
            (16, 40 + media * 108),
            name.replace("Fictional programme", "Fictional\nprogramme"),
            fill=INK,
            font=font,
        )
        for frame in range(4):
            image = scene(original("tv", frame, True, media), "tv", config, frame, True)
            channels.paste(image.convert("RGB"), (112 + frame * 130, 33 + media * 108))
    cd.text(
        (16, 365),
        "All eight current looks / native down-facing idle frame",
        fill=INK,
        font=font,
    )
    for index, character in enumerate(characters):
        image = Image.open(
            io.BytesIO(base64.b64decode(character["image"].split(",")[1]))
        )
        channels.paste(image, (20 + index * 77, 395), image)
        cd.text(
            (16 + index * 77, 437),
            character["name"],
            fill=INK,
            font=ImageFont.load_default(size=12),
        )
    output["channels.png"] = png(channels)
    motion = []
    fireplace = next(x for x in audit["items"] if x["key"] == "fireplace")["views"][0]
    r = fireplace["sprite"]
    with Image.open(ROOT / fireplace["path"]) as sheet:
        fire_sprite = sheet.convert("RGBA").crop(
            (r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"])
        )
    for frame in range(12):
        image = Image.new("RGB", (384, 120), BG)
        draw = ImageDraw.Draw(image)
        for index, (key, title) in enumerate(
            (("fireplace", "Flame"), ("tv", "TV channels"), ("record_player", "Record"))
        ):
            sprite = (
                fire_sprite
                if key == "fireplace"
                else original(key, frame % 4, True, frame // 4)
            )
            image.paste(
                scene(sprite, key, config, frame % 4, True).convert("RGB"),
                (index * 128, 24),
            )
            draw.text(
                (index * 128 + 8, 4),
                title,
                fill=INK,
                font=ImageFont.load_default(size=12),
            )
        motion.append(image.resize((768, 240), Image.Resampling.NEAREST))
    # One palette across the sequence avoids palette-induced background flicker.
    strip = Image.new("RGB", (768, 240 * len(motion)))
    for index, image in enumerate(motion):
        strip.paste(image, (0, index * 240))
    palette = strip.quantize(colors=128)
    frames = [
        image.quantize(palette=palette, dither=Image.Dither.NONE) for image in motion
    ]
    stream = io.BytesIO()
    frames[0].save(
        stream,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=250,
        loop=0,
    )
    output["motion.gif"] = stream.getvalue()
    evidence = {
        "status": "Offline artifact checks only; no browser, Phaser, database or device verification",
        "pillow": __version__,
        "inputs": {
            **audit["inputs"],
            "catalogue.json": digest(audit_bytes),
            str(CONFIG.relative_to(ROOT)).replace("\\", "/"): digest(
                CONFIG.read_bytes()
            ),
            str(TEMPLATE.relative_to(ROOT)).replace("\\", "/"): digest(
                TEMPLATE.read_bytes()
            ),
            str(Path(__file__).relative_to(ROOT)).replace("\\", "/"): digest(
                Path(__file__).read_bytes()
            ),
        },
        "existing_items": len(audit["items"]),
        "new_candidates": len(originals),
        "native_views_including_flips": sum(len(x["views"]) for x in cards),
        "characters": len(characters),
        "audio": [{k: v for k, v in x.items() if k != "url"} for x in tracks],
        "outputs": {
            name: {"bytes": len(data), "sha256": digest(data)}
            for name, data in output.items()
        },
    }
    output["evidence.json"] = (json.dumps(evidence, indent=2) + "\n").encode()
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    generated = build()
    for name, data in generated.items():
        target = OUT / name
        if args.check:
            if not target.is_file() or target.read_bytes() != data:
                raise SystemExit(f"Stale/missing review output: {name}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    print(
        f"{'Verified' if args.check else 'Built'} {len(generated)} review files; no services or playback"
    )
