"""Copy legacy LimeZu sheets, or export approved room furniture with --rooms."""

import argparse
import importlib.util
import json
import shutil
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--rooms", action="store_true", help="Export approved room furniture"
    )
    modes.add_argument(
        "--facings", action="store_true", help="Export approved furniture views"
    )
    parser.add_argument("--raw-dir", type=Path)
    parser.add_argument(
        "--output-dir", type=Path, help="Write room outputs to a scratch directory"
    )
    parser.add_argument(
        "--check", action="store_true", help="Compare without changing files"
    )
    args = parser.parse_args()
    frontend = Path(__file__).resolve().parents[1]
    repo = frontend.parent
    if args.rooms or args.facings:
        # Load only the adjacent module, including when Python runs with -I.
        spec = importlib.util.spec_from_file_location(
            "room_art", Path(__file__).with_name("room_art.py")
        )
        art = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(art)
        recipe_name = (
            "furniture-facings.json" if args.facings else "room-furniture.json"
        )
        recipe = json.loads(
            (frontend / "art" / recipe_name).read_text(encoding="utf-8")
        )
        outputs = art.prepare_art(
            recipe,
            args.raw_dir or repo / "art/raw/issue-2-research",
            repo,
            "furniture_facings" if args.facings else "room_furniture",
        )
        paths = {
            name: frontend
            / ("src/game" if name.endswith(".json") else "public/assets/rooms")
            / name
            for name in outputs
        }
        if args.output_dir:
            paths = {name: args.output_dir / name for name in outputs}
        art.write_outputs(outputs, paths, args.check)
        print(
            f"Artwork {'verified' if args.check else 'exported'}: {len(recipe['items'])} selected sprites"
        )
        return
    if args.check or args.output_dir:
        parser.error("--check and --output-dir require --rooms or --facings")
    raw = (
        args.raw_dir or repo / "art/raw/limezu-modern-interiors-free/Modern tiles_Free"
    )
    files = {
        "room_builder.png": raw / "Interiors_free/16x16/Room_Builder_free_16x16.png",
        "interiors.png": raw / "Interiors_free/16x16/Interiors_free_16x16.png",
    }
    for source in files.values():
        if not source.is_file():
            raise ValueError(
                f"Missing legacy LimeZu input: {source}; see docs/ASSETS.md"
            )
    out = frontend / "public/assets/limezu"
    out.mkdir(parents=True, exist_ok=True)
    (out / "characters").mkdir(exist_ok=True)
    for name, source in files.items():
        shutil.copyfile(source, out / name)
    print("Copied legacy sheets; characters are built by scripts/make_characters.py")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from error
