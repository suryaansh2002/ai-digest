"""Offline furniture/pose review: all existing turns/flips, explicit eligibility.

Candidate art/anchors only. Run in the existing Pillow 13 art environment.
Never writes to public/, src/ or the Phase 1 audit. --check compares outputs.
"""

import argparse
import base64
import importlib.util
import io
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

SCRIPT = Path(__file__).with_name("build_sit_sleep_audit.py")
spec = importlib.util.spec_from_file_location("sit_sleep_audit", SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
ROOT = audit.ROOT
OUT = ROOT / "docs/issue-21/rotation-review"
RECIPE = ROOT / "frontend/art/furniture-interaction-review.json"
DIRECTIONS = ["right", "up", "left", "down"]


def sleep_frame(reference, compact, tick):
    """New pixel-drawn lying body; preserve source head, never rotate standing art.

    This is a review candidate for LimeZu only. Native source pixels supply the
    palette/head; torso, resting arms, legs, feet and closed eyes are redrawn.
    """
    result = Image.new("RGBA", (48, 48))
    head = reference.crop((0, 10, 16, 23))
    skin = reference.getpixel((8, 20))
    outline = reference.getpixel((4, 31))
    face = ImageDraw.Draw(head)
    for x in [5, 10]:
        # Clear original eyes only in face colours, preserving fringe/hair.
        for y in [10, 11]:
            if head.getpixel((x, y))[:3] in [(58, 58, 80), (90, 68, 74), (103, 77, 73)]:
                face.point((x, y), fill=skin)
        if head.getpixel((x, 10))[:3] == skin[:3]:
            face.line((x - 1, 10, x + 1, 10), fill=outline)
    result.alpha_composite(head, (16, 1))
    draw = ImageDraw.Draw(result)
    shirt = reference.getpixel((5, 24))
    trim = reference.getpixel((5, 25))
    trousers = reference.getpixel((5, 28))
    shoe = reference.getpixel((5, 30))
    end = 23 if compact else 30
    draw.polygon(
        [
            (20, 14),
            (27, 14),
            (29, 17),
            (28, end - 6),
            (26, end - 4),
            (21, end - 4),
            (19, end - 6),
            (18, 17),
        ],
        fill=outline,
    )
    draw.polygon(
        [(21, 14), (26, 14), (28, 17), (26, end - 6), (21, end - 6), (19, 17)],
        fill=shirt,
    )
    draw.line((21, 16, 26, 16), fill=trim)
    draw.line((22, 18 + tick, 25, 18 + tick), fill=trim)
    # Arms rest at the sides of the torso; legs are separately drawn and relaxed.
    draw.line((19, 17, 19, end - 7), fill=skin, width=2)
    draw.line((28, 17, 28, end - 7), fill=skin, width=2)
    draw.rectangle((21, end - 6, 23, end), fill=trousers)
    draw.rectangle((25, end - 6, 27, end), fill=trousers)
    draw.rectangle((21, end + 1, 23, end + 2), fill=shoe)
    draw.rectangle((25, end + 1, 27, end + 2), fill=shoe)
    return result


def validate(recipe, catalogue):
    """Deny undeclared items/views; no inferred seats from names or footprints."""
    if recipe["default"] != "deny":
        raise ValueError("Review eligibility must fail closed")
    items = {item["key"]: item for item in catalogue["items"]}
    if set(recipe["items"]) != set(items):
        raise ValueError("Review recipe must account for every audited candidate")
    for key, rule in recipe["items"].items():
        if rule["action"] != items[key]["action"] or rule["capacity"] not in [1, 2]:
            raise ValueError(f"Invalid action/capacity: {key}")
        rotations = {str(view["rotation"]): view for view in items[key]["views"]}
        if set(rule["views"]) != set(rotations):
            raise ValueError(f"Missing/unsupported review view: {key}")
        for angle, view_rule in rule["views"].items():
            if "disabled" in view_rule:
                if not view_rule["disabled"] or "spots" in view_rule:
                    raise ValueError(
                        f"Disabled view must explain and have no spots: {key}"
                    )
                continue
            sprite = rotations[angle]["sprite"]
            if (
                view_rule["facing"] not in DIRECTIONS
                or len(view_rule["spots"]) != rule["capacity"]
            ):
                raise ValueError(f"Invalid spot count/facing: {key}")
            if len({tuple(point) for point in view_rule["spots"]}) != rule["capacity"]:
                raise ValueError(f"Duplicate spots: {key}")
            for x, y in view_rule["spots"]:
                if not (0 <= x < sprite["w"] and 0 <= y < sprite["h"]):
                    raise ValueError(f"Spot outside crop: {key}")
            for x, y, w, h in view_rule.get("foreground", []):
                if (
                    min(x, y) < 0
                    or min(w, h) <= 0
                    or x + w > sprite["w"]
                    or y + h > sprite["h"]
                ):
                    raise ValueError(f"Invalid explicit foreground crop: {key}")


def view_spots(view_rule, width, flipped):
    return [
        {"id": "AB"[i], "x": width - 1 - x if flipped else x, "y": y}
        for i, (x, y) in enumerate(view_rule.get("spots", []))
    ]


def build():
    catalogue_path = ROOT / "docs/issue-21/phase-1/catalogue.json"
    catalogue = json.loads(catalogue_path.read_text())
    recipe = json.loads(RECIPE.read_text())
    validate(recipe, catalogue)
    inputs = {
        str(path.relative_to(ROOT)).replace("\\", "/"): audit.sha(path.read_bytes())
        for path in [
            SCRIPT,
            Path(__file__),
            RECIPE,
            catalogue_path,
            ROOT / "frontend/art/sit-sleep-review.html",
        ]
    }
    for path, digest in catalogue["inputs"].items():
        if audit.sha((ROOT / path).read_bytes()) != digest:
            raise ValueError(f"Stale Phase 1 catalogue input: {path}")
        inputs[path] = digest
    archive_path, expected = next(iter(audit.ARCHIVES.items()))
    if audit.sha((ROOT / archive_path).read_bytes()) != expected:
        raise ValueError("Unexpected source archive")
    inputs[archive_path] = expected
    frames, descriptors = [], {}
    with zipfile.ZipFile(ROOT / archive_path) as pack:
        for key, name, base, filename, ramp, extra in audit.LEGACY:
            descriptors[key] = {"name": name, "family": "limezu", "poses": {}}

            def add_pose(label, cells, origin, status):
                indices = []
                for cell in cells:
                    index = len(frames)
                    full = Image.new("RGBA", (48, 48))
                    full.alpha_composite(cell, (0, 0))
                    frames.append(full)
                    indices.append(
                        {
                            "x": (index % 8) * 48,
                            "y": (index // 8) * 48,
                            "w": 48,
                            "h": 48,
                        }
                    )
                descriptors[key]["poses"][label] = {
                    "frames": indices,
                    "origin": origin,
                    "status": status,
                }

            for label, action, group, width, origin in [
                ("down", "sit3", 0, 16, [8, 27]),
                ("down-pair", "sit3", 1, 16, [8, 27]),
                ("right", "sit", 0, 32, [16, 26]),
                ("left", "sit", 1, 32, [16, 26]),
                ("up", "sit2", 0, 32, [16, 20]),
                ("up-pair", "sit2", 1, 32, [16, 20]),
            ]:
                path = f"Modern tiles_Free/Characters_free/{base}_{action}_16x16.png"
                sheet = audit.recolour(
                    audit.read_image(pack.read(path)), base, ramp, extra
                )
                cells = [
                    sheet.crop(
                        ((group * 6 + i) * width, 0, (group * 6 + i + 1) * width, 32)
                    )
                    for i in range(6)
                ]
                # Normalise into 48px cells but retain the original hip anchor.
                add_pose(
                    label,
                    cells,
                    origin,
                    "Existing source loop / candidate facing and hip alignment",
                )
            ref_path = (
                f"frontend/public/assets/limezu/characters/{filename}_idle_anim.png"
            )
            data = (ROOT / ref_path).read_bytes()
            inputs[ref_path] = audit.sha(data)
            reference = audit.read_image(data).crop((288, 0, 304, 32))
            for length in ["compact", "full"]:
                add_pose(
                    f"sleep-{length}",
                    [sleep_frame(reference, length == "compact", i) for i in [0, 1]],
                    [24, 7],
                    "New pixel-drawn lying-body candidate; source head/palette, redrawn limbs and eyes",
                )
    atlas = Image.new("RGBA", (384, ((len(frames) + 7) // 8) * 48))
    for i, frame in enumerate(frames):
        atlas.alpha_composite(frame, ((i % 8) * 48, (i // 8) * 48))
    sheets = {}
    views = []
    for item in catalogue["items"]:
        rule = recipe["items"][item["key"]]
        for source in item["views"]:
            angle = str(source["rotation"])
            view_rule = rule["views"][angle]
            path = source["path"]
            if path not in sheets:
                sheets[path] = audit.read_image((ROOT / path).read_bytes())
            rect = source["sprite"]
            x, y, w, h = (rect[k] for k in ["x", "y", "w", "h"])
            crop = sheets[path].crop((x, y, x + w, y + h))
            if source["flipped"]:
                crop = crop.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            disabled = view_rule.get("disabled")
            spots = view_spots(view_rule, w, source["flipped"])
            masks = []
            for mx, my, mw, mh in view_rule.get("foreground", []):
                masks.append([w - mx - mw if source["flipped"] else mx, my, mw, mh])
            views.append(
                {
                    "id": f"{item['key']}-{angle}-{'flip' if source['flipped'] else 'normal'}",
                    "key": item["key"],
                    "name": item["name"],
                    "rotation": source["rotation"],
                    "flipped": source["flipped"],
                    "action": rule["action"],
                    "capacity": rule["capacity"],
                    "allowed": not bool(disabled),
                    "reason": disabled,
                    "width": w,
                    "height": h,
                    "facing": view_rule.get("facing"),
                    "spots": spots,
                    "foreground": masks,
                    "sleepLength": rule.get("sleepLength"),
                    "_image": crop,
                }
            )

    # All thumbnails use the same native anchors and explicit layering as the gallery.
    def render(view, tick=0, pair=False, primary="char_01", partner="char_03"):
        image = Image.new("RGBA", (112, 112), "#F3EEFF")
        tile = ImageDraw.Draw(image)
        for x in range(0, 112, 16):
            tile.line((x, 0, x, 111), fill="#E7E0EF")
        for y in range(0, 112, 16):
            tile.line((0, y, 111, y), fill="#E7E0EF")
        dx, dy = (112 - view["width"]) // 2, (112 - view["height"]) // 2 + 8
        image.alpha_composite(view["_image"], (dx, dy))
        if not view["allowed"]:
            tile.line(
                (dx, dy, dx + view["width"], dy + view["height"]),
                fill="#E8527A",
                width=2,
            )
            return image
        active = view["spots"] if pair else view["spots"][:1]
        for index, spot in sorted(enumerate(active), key=lambda row: row[1]["y"]):
            character = primary if index == 0 else partner
            pose_name = (
                f"sleep-{view['sleepLength']}"
                if view["action"] == "sleep"
                else view["facing"]
            )
            if index and pose_name in ["down", "up"]:
                pose_name += "-pair"
            pose = descriptors[character]["poses"][pose_name]
            pose_tick = tick // 3 if view["action"] == "sleep" else tick
            rectangle = pose["frames"][pose_tick % len(pose["frames"])]
            cell = atlas.crop(
                (
                    rectangle["x"],
                    rectangle["y"],
                    rectangle["x"] + 48,
                    rectangle["y"] + 48,
                )
            )
            ox, oy = pose["origin"]
            if view["flipped"]:
                cell = cell.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                ox = 47 - ox
            image.alpha_composite(cell, (dx + spot["x"] - ox, dy + spot["y"] - oy))
        for mx, my, mw, mh in view["foreground"]:
            image.alpha_composite(
                view["_image"].crop((mx, my, mx + mw, my + mh)), (dx + mx, dy + my)
            )
        return image

    output = {"poses.png": audit.png(atlas)}
    # Shared furniture atlas avoids 84 separate image downloads/files.
    furniture_atlas = Image.new("RGBA", (512, ((len(views) + 7) // 8) * 64))
    for i, view in enumerate(views):
        vx, vy = (i % 8) * 64, (i // 8) * 64
        furniture_atlas.alpha_composite(view["_image"], (vx, vy))
        view["sprite"] = {"x": vx, "y": vy, "w": view["width"], "h": view["height"]}
    output["furniture.png"] = audit.png(furniture_atlas)
    for group, chosen in [
        ("all-views", views),
        (
            "paired-sofas",
            [v for v in views if v["capacity"] == 2 and v["action"] == "sit"],
        ),
        (
            "paired-beds",
            [v for v in views if v["capacity"] == 2 and v["action"] == "sleep"],
        ),
    ]:
        columns = 4
        row_height = 280
        contact = Image.new(
            "RGB",
            (1120, 80 + ((len(chosen) + columns - 1) // columns) * row_height),
            audit.BG,
        )
        painter = ImageDraw.Draw(contact)
        audit.text(
            painter,
            (18, 14),
            f"{group.replace('-', ' ').title()} | visual candidates, not game screenshots",
            21,
        )
        audit.text(
            painter,
            (18, 45),
            "Luke + Chloe on two-place pieces. Pink slash = no logical/reviewed seat for this view. Native art at 2x.",
            13,
        )
        for i, view in enumerate(chosen):
            x, y = (i % columns) * 280, 80 + (i // columns) * row_height
            painter.rounded_rectangle(
                (x + 4, y + 4, x + 276, y + 276), radius=10, fill="white"
            )
            audit.text(painter, (x + 12, y + 10), view["name"], 14)
            audit.text(
                painter,
                (x + 12, y + 31),
                f"{view['rotation']} deg / {'flip' if view['flipped'] else 'normal'} / {view['capacity']} spot(s)",
                12,
            )
            rendered = render(view, pair=view["capacity"] == 2)
            contact.paste(
                rendered.resize((224, 224), Image.Resampling.NEAREST), (x + 28, y + 50)
            )
        output[f"{group}.png"] = audit.png(contact)
    # A single paused-by-gallery loop; GIF is an optional normal-motion reference.
    sofa_views = [v for v in views if v["key"] == "sofa_cozy_rose"]
    animation = []
    for tick in range(6):
        sheet = Image.new("RGB", (896, 510), audit.BG)
        painter = ImageDraw.Draw(sheet)
        audit.text(
            painter,
            (10, 6),
            "Rose sofa / all existing turns + flips / both partners / source-loop candidates",
            16,
        )
        for i, view in enumerate(sofa_views):
            x, y = (i % 4) * 224, 30 + (i // 4) * 240
            audit.text(
                painter,
                (x + 8, y),
                f"{view['rotation']} deg / {'flip' if view['flipped'] else 'normal'}",
                12,
            )
            sheet.paste(
                render(view, tick, pair=True).resize(
                    (224, 224), Image.Resampling.NEAREST
                ),
                (x, y + 15),
            )
        animation.append(sheet)
    stream = io.BytesIO()
    animation[0].save(
        stream,
        format="GIF",
        save_all=True,
        append_images=animation[1:],
        duration=170,
        loop=0,
        disposal=2,
    )
    output["rotated-sofa-pair.gif"] = stream.getvalue()
    data = {
        "status": "Visual candidates only; anchors and original sleep drawings unapproved; no runtime seating",
        "characters": descriptors,
        "views": [{k: v for k, v in view.items() if k != "_image"} for view in views],
        "counts": {
            "allViews": len(views),
            "candidateViews": sum(v["allowed"] for v in views),
            "disabledViews": sum(not v["allowed"] for v in views),
        },
        "limits": "Four LimeZu looks only. Bumblebee poses and production entry/exit/pathfinding/networking remain unimplemented.",
    }
    output["review.json"] = (json.dumps(data, indent=2) + "\n").encode()
    template = (ROOT / "frontend/art/sit-sleep-review.html").read_text(encoding="utf-8")
    inline = json.dumps(data).replace("<", "\\u003c")
    for name in ["poses.png", "furniture.png"]:
        template = template.replace(
            f"__{name}__",
            "data:image/png;base64," + base64.b64encode(output[name]).decode(),
        )
    output["index.html"] = template.replace("__REVIEW_DATA__", inline).encode()
    output["evidence.json"] = (
        json.dumps(
            {
                "inputs": inputs,
                "sourceCredits": "LimeZu non-commercial source derivatives; current furniture permissions apply. New lying body/limb pixel recipes authored in this repo.",
                "newArtStatus": "Review only, not accepted or shipped",
                "outputs": {name: audit.sha(value) for name, value in output.items()},
            },
            indent=2,
        )
        + "\n"
    ).encode()
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    outputs = build()
    for name, data in outputs.items():
        path = OUT / name
        if args.check:
            if not path.exists() or path.read_bytes() != data:
                raise ValueError(f"Stale furniture pose review: {name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    print(
        f"{'Checked' if args.check else 'Wrote'} {len(outputs)} files: 84 views, 76 candidates, 8 blocked views; review only."
    )


if __name__ == "__main__":
    main()
