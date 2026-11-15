"""Adopt the user-approved Phase 2 pixels; no raw archive or new art generation.

Prunes proof-only walk/idle cells, deduplicates pose frames and prepares explicit
view/spot metadata. --check compares without writing. Run in the pinned art venv.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "docs/issue-21/phase-2"
DEST = ROOT / "frontend/public/assets/characters/poses/v1"
GENERATED = ROOT / "frontend/src/game"
APPROVED = {
    "poses.png": "cba7ab12e72a79945185ef408ec9e84b1aa9303847a19d24f9c9e72e465bd2bd",
    "proof.json": "49182a43543e780d92e010879aeac6a7b7c6face6be445d1b59aa35dec95051c",
}


# Views added after the approved Phase 2 proof (#108). A bed turns like its picture, so its approved sleeping spots
# and blanket move with the same exact quarter turn, and the lying figure is turned with them (`angle`).
TURNED_BEDS = [
    "bed_basic",
    "bed_cream",
    "bed_red",
    "bed_tall_cream",
    "bed_tall_blue",
    "bed_double_blue",
    "bed_double_olive",
    "bed_single_grey",
]
# A cosy armchair is turned the same way, but the person must face along the seat, so these are placed by hand on
# the turned 32x32 picture: the seat centre, and the near arm drawn over the sitter's legs.
TURNED_ARMCHAIRS = {
    "armchair_cozy_cream": None,
    "armchair_cozy_grey": None,
}
ARMCHAIR_VIEWS = {
    "90": {
        "facing": "left",
        "spots": [{"id": "A", "x": 9, "y": 16}],
        "foreground": [[0, 25, 14, 7]],
    },
    "270": {
        "facing": "right",
        "spots": [{"id": "A", "x": 22, "y": 15}],
        "foreground": [[18, 25, 14, 7]],
    },
}


def turn_point(x, y, width, height, rotation):
    return (height - 1 - y, x) if rotation == 90 else (y, width - 1 - x)


def turn_rect(rect, width, height, rotation):
    x, y, w, h = rect
    return [height - (y + h), x, h, w] if rotation == 90 else [y, width - (x + w), h, w]


def turned_views(proof):
    """Derived views for the turned bed and armchair pictures; deterministic, no new pixels."""
    base = {
        view["key"]: view
        for view in proof["views"]
        if view["allowed"] and not view["flipped"] and view["rotation"] == 0
    }
    out = {}
    for key in TURNED_BEDS:
        view = base[key]
        entry = out.setdefault(key, {})
        for rotation in (90, 270):
            spots = []
            for spot in view["spots"]:
                x, y = turn_point(
                    spot["x"], spot["y"], view["width"], view["height"], rotation
                )
                spots.append({"id": spot["id"], "x": x, "y": y})
            entry[str(rotation)] = {
                "facing": "right" if rotation == 90 else "left",
                "sleepLength": view["sleepLength"],
                "spots": spots,
                "foreground": [
                    turn_rect(r, view["width"], view["height"], rotation)
                    for r in view["foreground"]
                ],
                "angle": rotation,
            }
    for key in TURNED_ARMCHAIRS:
        out[key] = {
            rotation: {"sleepLength": None, **view}
            for rotation, view in ARMCHAIR_VIEWS.items()
        }
    return out


def outputs():
    proof = json.loads((SOURCE / "proof.json").read_text())
    evidence = json.loads((SOURCE / "evidence.json").read_text())
    for path in ["proof.json", "poses.png"]:
        if (
            hashlib.sha256((SOURCE / path).read_bytes()).hexdigest() != APPROVED[path]
            or evidence["outputs"][path] != APPROVED[path]
        ):
            raise ValueError(f"Unreviewed pose source: {path}")
    atlas = Image.open(SOURCE / "poses.png").convert("RGBA")
    cells = []
    cache = {}
    characters = {}
    for key, character in proof["characters"].items():
        characters[key] = {"family": character["family"], "poses": {}}
        for label, pose in character["poses"].items():
            packaged = {"origin": pose["origin"]}
            for action, source in [
                ("hold", "frames"),
                ("enter", "entry"),
                ("exit", "exit"),
            ]:
                packaged[action] = []
                for frame in pose[source]:
                    image = atlas.crop(
                        (frame["x"], frame["y"], frame["x"] + 48, frame["y"] + 48)
                    )
                    digest = hashlib.sha256(image.tobytes()).hexdigest()
                    if digest not in cache:
                        cache[digest] = len(cells)
                        cells.append(image)
                    packaged[action].append(
                        {
                            "frame": cache[digest],
                            "origin": frame["origin"],
                            "bounds": frame["bounds"],
                        }
                    )
            characters[key]["poses"][label] = packaged
    image = Image.new("RGBA", (768, ((len(cells) + 15) // 16) * 48))
    for i, cell in enumerate(cells):
        image.alpha_composite(cell, (i % 16 * 48, i // 16 * 48))
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    png = stream.getvalue()
    interactions = {}
    for view in proof["views"]:
        if not view["allowed"] or view["flipped"]:
            continue
        entry = interactions.setdefault(
            view["key"],
            {"type": view["action"], "capacity": view["capacity"], "views": {}},
        )
        entry["views"][str(view["rotation"])] = {
            "facing": view["facing"],
            "sleepLength": view["sleepLength"],
            "spots": view["spots"],
            "foreground": view["foreground"],
        }
    for key, views in turned_views(proof).items():
        interactions[key]["views"].update(views)
    meta = {
        "version": 1,
        "url": "/assets/characters/poses/v1/atlas.png",
        "cell": 48,
        "columns": 16,
        "width": image.width,
        "height": image.height,
        "cells": len(cells),
        "sha256": hashlib.sha256(png).hexdigest(),
        "characters": characters,
    }
    provenance = {
        "approval": "User approved the Phase 2 art proof and remaining phases on 2026-11-12",
        "sourceEvidenceSha256": hashlib.sha256(
            (SOURCE / "evidence.json").read_bytes()
        ).hexdigest(),
        "sourcePoseSha256": evidence["outputs"]["poses.png"],
        "sourceMetadataSha256": evidence["outputs"]["proof.json"],
        "atlasSha256": meta["sha256"],
        "cells": len(cells),
        "baseRgbaBytes": image.width * image.height * 4,
        "licenses": "LimeZu-derived characters: non-commercial edits/use only. Ordinary Bumblebee: CC0-1.0. Furniture retains its existing licences.",
    }
    notice = "Furniture character poses\nLimeZu Modern Interiors Free v2.2: non-commercial project use and edits only; no resale.\nhttps://limezu.itch.io/moderninteriors\nOrdinary Bumblebee Customizable Character Pack: CC0-1.0.\nhttps://ordinary-bumblebee.itch.io/customizable-character-pack\nNew pose/transition pixel recipes are derived from these sources. See docs/ASSETS.md.\n"
    return {
        DEST / "atlas.png": png,
        DEST / "NOTICE.txt": notice.encode(),
        GENERATED / "characterPoses.generated.json": (
            json.dumps(meta, indent=2) + "\n"
        ).encode(),
        GENERATED / "furnitureInteractions.generated.json": (
            json.dumps(interactions, indent=2) + "\n"
        ).encode(),
        ROOT / "frontend/art/character-poses.json": (
            json.dumps(provenance, indent=2) + "\n"
        ).encode(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, data in outputs().items():
        if args.check:
            if not path.exists() or path.read_bytes() != data:
                raise ValueError(f"Stale production poses: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    print("Approved character pose package " + ("checked" if args.check else "written"))


if __name__ == "__main__":
    main()
