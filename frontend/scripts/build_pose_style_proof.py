"""Phase 2: both families/eight looks, new poses, transition strips and review data.

Only writes docs/issue-21/phase-2; original source art and runtime game unchanged.
Run export_pose_style_runtime.ts first. --check compares without writing.
"""

import argparse
import base64
import copy
import importlib.util
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

from pose_style_art import (
    crouch,
    normalise,
    recline,
    seated_bumblebee,
    sleeping_bumblebee,
)

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/issue-21/phase-2"
spec = importlib.util.spec_from_file_location(
    "rotation_review", Path(__file__).with_name("build_furniture_pose_review.py")
)
rotation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rotation)
audit = rotation.audit


def build():
    base = rotation.build()
    original = json.loads(base["review.json"])
    catalogue = json.loads((ROOT / "docs/issue-21/phase-1/catalogue.json").read_text())
    previous = audit.read_image(base["poses.png"])
    preset = json.loads((ROOT / "frontend/art/character-presets.json").read_text())
    inventory = json.loads((ROOT / "docs/issue-5/bumblebee/inventory.json").read_text())
    inputs = {
        str(p.relative_to(ROOT)).replace("\\", "/"): audit.sha(p.read_bytes())
        for p in [
            Path(__file__),
            Path(__file__).with_name("pose_style_art.py"),
            ROOT / "frontend/art/pose-style-runtime.ts",
            ROOT / "frontend/art/pose-style-review.html",
            OUT / "runtime.js",
            ROOT / "frontend/art/character-presets.json",
            ROOT / "docs/issue-5/bumblebee/inventory.json",
            ROOT / "frontend/scripts/build_furniture_pose_review.py",
            ROOT / "frontend/art/furniture-interaction-review.json",
            ROOT / "frontend/art-e2e/pose-styles.ts",
            ROOT / "frontend/art-e2e/pose-styles.html",
            ROOT / "frontend/src/game/entities/Avatar.ts",
            ROOT / "frontend/src/game/entities/FurnitureLayer.ts",
        ]
    }
    inputs.update(json.loads(base["evidence.json"])["inputs"])
    raw, expected = list(audit.ARCHIVES.items())[1]
    if audit.sha((ROOT / raw).read_bytes()) != expected:
        raise ValueError("Unreviewed Bumblebee archive")
    inputs[raw] = expected
    lookup = {
        (v["action"], v["direction"], v["layer"]): (name, v)
        for name, v in inventory["files"].items()
    }
    frames = []
    cached_cells = {}
    characters = {}

    def add(cells, origin):
        result = []
        for cell in cells:
            if cell.size != (48, 48) or not cell.getbbox():
                raise ValueError("Invalid/empty native pose")
            digest = audit.sha(cell.tobytes())
            if digest not in cached_cells:
                cached_cells[digest] = len(frames)
                frames.append(cell)
            i = cached_cells[digest]
            result.append(
                {
                    "x": i % 16 * 48,
                    "y": i // 16 * 48,
                    "w": 48,
                    "h": 48,
                    "origin": list(origin),
                    "bounds": list(cell.getbbox()),
                }
            )
        return result

    with zipfile.ZipFile(ROOT / raw) as pack:
        for character in catalogue["characters"]:
            key = character["key"]
            family = character["family"]
            width = character["layout"]["width"]
            count = character["layout"]["framesPerDirection"]
            characters[key] = {"name": character["name"], "family": family, "poses": {}}
            sources = {}
            for action in ["idle", "run"]:
                path = character["sheets"][action]["path"]
                data = (ROOT / path).read_bytes()
                inputs[path] = audit.sha(data)
                if audit.sha(data) != character["sheets"][action]["sha256"]:
                    raise ValueError("Character source changed")
                sheet = audit.read_image(data)
                sources[action] = {
                    direction: [
                        sheet.crop(
                            (
                                (d * count + i) * width,
                                0,
                                (d * count + i + 1) * width,
                                32,
                            )
                        )
                        for i in range(count)
                    ]
                    for d, direction in enumerate(rotation.DIRECTIONS)
                }
            layer_sources = {}
            if family == "bumblebee":
                selected = next(p for p in preset["presets"] if p["key"] == key)
                chosen = {
                    **selected["outfit"],
                    "body": selected["person"]["skin"],
                    "hair": selected["person"]["hair"],
                    "eyes": selected["person"]["eyes"],
                }
                for direction in rotation.DIRECTIONS:
                    layers = {}
                    for layer, row in chosen.items():
                        if direction == "up" and layer == "eyes":
                            layers[layer] = Image.new("RGBA", (32, 32))
                            continue
                        path, record = lookup[("Idle", direction, layer)]
                        data = pack.read(path)
                        if audit.sha(data) != record["sha256"]:
                            raise ValueError(f"Layer changed: {path}")
                        image = audit.read_image(data)
                        layers[layer] = image.crop((0, row * 32, 32, row * 32 + 32))
                    assembled = Image.new("RGBA", (32, 32))
                    for layer in ["body", "eyes", "bottoms", "shoes", "tops", "hair"]:
                        assembled.alpha_composite(layers[layer])
                    if assembled.tobytes() != sources["idle"][direction][0].tobytes():
                        raise ValueError(
                            "Bumblebee layer mapping no longer matches shipped character"
                        )
                    layer_sources[direction] = layers
            for label in [
                "down",
                "down-pair",
                "up",
                "up-pair",
                "right",
                "left",
                "sleep-compact",
                "sleep-full",
            ]:
                direction = "down" if label.startswith("sleep") else label.split("-")[0]
                sleeping = label.startswith("sleep")
                origin = [24, 14] if sleeping else [24, 28]
                reference = sources["idle"][direction][0]
                if family == "limezu":
                    old = original["characters"][key]["poses"][label]
                    held = [
                        normalise(
                            previous.crop((f["x"], f["y"], f["x"] + 48, f["y"] + 48)),
                            old["origin"],
                            origin,
                        )
                        for f in old["frames"]
                    ]
                    attribution = (
                        "Existing LimeZu sitting loop"
                        if not sleeping
                        else "Existing review lying-body pixel recipe"
                    )
                elif sleeping:
                    held = [
                        normalise(
                            sleeping_bumblebee(
                                layer_sources["down"], label.endswith("compact"), i
                            ),
                            [24, 11],
                            origin,
                        )
                        for i in [0, 1]
                    ]
                    attribution = "New Bumblebee closed-eye/lying-body pixel recipe; native source head/hair and clothing palette"
                else:
                    held = [seated_bumblebee(reference, direction, i) for i in [0, 1]]
                    attribution = "New Bumblebee folded-garment/bent-knee pixel recipe; native head/hair/clothes retained"
                # Endpoints share native scale; in-betweens have genuinely redrawn legs/body.
                entry = [
                    crouch(reference, family, 1),
                    recline(held[0]) if sleeping else crouch(reference, family, 2),
                    held[0],
                ]
                entry_origins = [[24, 40], origin if sleeping else [24, 40], origin]
                entry_frames = []
                for cell, anchor in zip(entry, entry_origins):
                    entry_frames.extend(add([cell], anchor))
                standing = [
                    normalise(cell, [width // 2, 32], [24, 40])
                    for cell in sources["idle"][direction]
                ]
                walking = [
                    normalise(cell, [width // 2, 32], [24, 40])
                    for cell in sources["run"][direction]
                ]
                exit_frames = [
                    entry_frames[1],
                    entry_frames[0],
                    add([standing[0]], [24, 40])[0],
                ]
                characters[key]["poses"][label] = {
                    "origin": origin,
                    "frames": add(held, origin),
                    "entry": entry_frames,
                    "exit": exit_frames,
                    "standing": add(standing, [24, 40]),
                    "walking": add(walking, [24, 40]),
                    "approaching": add(
                        [
                            normalise(cell, [width // 2, 32], [24, 40])
                            for cell in sources["run"][
                                {
                                    "up": "down",
                                    "down": "up",
                                    "left": "right",
                                    "right": "left",
                                }[direction]
                            ]
                        ],
                        [24, 40],
                    ),
                    "provenance": attribution,
                }

    atlas = Image.new("RGBA", (768, ((len(frames) + 15) // 16) * 48))
    for i, frame in enumerate(frames):
        atlas.alpha_composite(frame, (i % 16 * 48, i // 16 * 48))
    views = copy.deepcopy(original["views"])
    for view in views:
        if view["allowed"] and view["capacity"] == 2 and view["rotation"] in [0, 180]:
            # Reserve enough frontal head spacing for the wider family, without scaling people.
            for spot in view["spots"]:
                native = view["width"] - 1 - spot["x"] if view["flipped"] else spot["x"]
                native = (
                    (12 if view["width"] == 47 else 13)
                    if native < view["width"] / 2
                    else 35
                )
                spot["x"] = view["width"] - 1 - native if view["flipped"] else native
    data = {
        "status": "Phase 2 two-family art proof; visual acceptance pending, not production interactions",
        "characters": characters,
        "views": views,
        "counts": {
            "characters": 8,
            "families": 2,
            "views": 84,
            "candidateViews": 76,
            "disabledViews": 8,
            "atlasCells": len(frames),
        },
        "atlas": {"width": atlas.width, "height": atlas.height, "cell": 48},
        "limits": "Choreographed visual proof. No gameplay pathfinding, reservations or networking. Eight sideways armchair views remain unavailable.",
    }
    outputs = {
        "poses.png": audit.png(atlas),
        "furniture.png": base["furniture.png"],
        "proof.json": (json.dumps(data, indent=2) + "\n").encode(),
    }
    # Whole-action contact sheet across all eight looks, at native scale + pixel enlargement.
    contact = Image.new("RGB", (1200, 88 + 8 * 154), audit.BG)
    painter = ImageDraw.Draw(contact)
    audit.text(
        painter,
        (18, 14),
        "Both existing styles | sitting + sleeping + entry/exit candidates",
        23,
    )
    audit.text(
        painter,
        (18, 48),
        "2x native pixels. Existing identities preserved; new art is for review, not visual approval or gameplay completion.",
        14,
    )
    columns = [
        ("Stand", "standing", 0),
        ("Lower", "entry", 0),
        ("Sit", "frames", 0),
        ("Rise", "exit", 1),
        ("Stand", "standing", 0),
        ("Recline", "entry", 1),
        ("Sleep", "frames", 0),
        ("Get up", "exit", 0),
    ]
    for row, (key, character) in enumerate(characters.items()):
        y = 88 + row * 154
        audit.panel(
            contact,
            (8, y, 1192, y + 146),
            f"{character['name']} / {character['family']}",
        )
        for col, (title, group, index) in enumerate(columns):
            pose = character["poses"]["down" if col < 4 else "sleep-full"]
            f = pose[group][index]
            cell = atlas.crop((f["x"], f["y"], f["x"] + 48, f["y"] + 48))
            x = 205 + col * 120
            audit.text(painter, (x, y + 10), title, 12)
            audit.paste_scaled(contact, cell, (x, y + 36), 2)
    outputs["all-styles-sequences.png"] = audit.png(contact)
    template = (ROOT / "frontend/art/pose-style-review.html").read_text(
        encoding="utf-8"
    )
    for name in ["poses.png", "furniture.png"]:
        template = template.replace(
            f"__{name}__",
            "data:image/png;base64," + base64.b64encode(outputs[name]).decode(),
        )
    template = template.replace(
        "__REVIEW_DATA__", json.dumps(data).replace("<", "\\u003c")
    ).replace("__POSE_RUNTIME__", (OUT / "runtime.js").read_text())
    outputs["index.html"] = template.encode()
    outputs["evidence.json"] = (
        json.dumps(
            {
                "inputs": inputs,
                "scope": "Eight looks/two families, native-pixel recipes, source layer composition checked against current Bumblebee identity; visual approval pending",
                "outputs": {name: audit.sha(value) for name, value in outputs.items()},
            },
            indent=2,
        )
        + "\n"
    ).encode()
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    outputs = build()
    for name, data in outputs.items():
        path = OUT / name
        if args.check:
            if not path.exists() or path.read_bytes() != data:
                raise ValueError(f"Stale Phase 2 art: {name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    print(
        f"{'Checked' if args.check else 'Wrote'} Phase 2: 8 looks, 2 styles, 84 view decisions, entry/hold/exit/standing/walking."
    )


if __name__ == "__main__":
    main()
