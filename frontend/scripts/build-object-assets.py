"""Adopt approved #22 original recipes as bounded runtime assets, without services."""

import argparse
import hashlib
import json
from pathlib import Path

from build_object_review import audio, original, png
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def outputs():
    frames = {}
    pictures = []

    def add(name, key, **kwargs):
        frames[name] = {"x": len(pictures) * 48, "y": 0, "w": 48, "h": 44}
        pictures.append(original(key, **kwargs))

    for key in ("tv", "record_player", "piano"):
        add(key, key)
    for media, name in enumerate(("aquarium", "scenery", "programme")):
        for frame in range(4):
            add(f"tv_{name}_{frame}", "tv", on=True, media=media, frame=frame)
    for frame in range(4):
        add(f"record_player_{frame}", "record_player", on=True, frame=frame)
    for frame in range(3):
        add(f"piano_{frame}", "piano", on=True, frame=frame)
    sheet = Image.new("RGBA", (48 * len(pictures), 44))
    for i, image in enumerate(pictures):
        sheet.alpha_composite(image, (48 * i, 0))
    data = {"frontend/public/assets/objects/objects.png": png(sheet)}
    metadata = {
        "url": "/assets/objects/objects.png",
        "width": sheet.width,
        "height": 44,
        "frames": frames,
    }
    data["frontend/src/game/objectArt.generated.json"] = (
        json.dumps(metadata, indent=2) + "\n"
    ).encode()
    levels = {}
    for key in ("calm", "playful", "evening", "piano_c", "piano_e", "piano_g"):
        music = not key.startswith("piano")
        wav, info = audio(key, 16000, 8 if music else 0.8)
        path = f"frontend/public/assets/audio/object-{key.replace('_', '-')}.wav"
        data[path] = wav
        levels[key] = {
            **info,
            "bytes": len(wav),
            "sha256": hashlib.sha256(wav).hexdigest(),
        }
    assert sum(info["bytes"] for info in levels.values()) < 900000
    evidence = {
        "source": "approved build_object_review.py original recipes",
        "frames": len(frames),
        "audio": levels,
        "inputs": {
            p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
            for p in (
                "frontend/scripts/build_object_review.py",
                "frontend/scripts/build-object-assets.py",
            )
        },
    }
    data["docs/issue-22/phase-4/assets.json"] = (
        json.dumps(evidence, indent=2) + "\n"
    ).encode()
    return data


def main():
    check = argparse.ArgumentParser()
    check.add_argument("--check", action="store_true")
    args = check.parse_args()
    for path, data in outputs().items():
        target = ROOT / path
        if args.check:
            if not target.exists() or target.read_bytes() != data:
                raise ValueError(f"Stale generated object asset: {path}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    print(
        "Verified original object sheet, six WAVs and provenance"
        if args.check
        else "Generated runtime object assets"
    )


if __name__ == "__main__":
    main()
