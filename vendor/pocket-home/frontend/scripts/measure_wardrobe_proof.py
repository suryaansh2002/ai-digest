"""Offline Phase 4 measurements; raw archive needed only for this experiment.

Results default to ignored research files. Timings are observations, not gates.
Use --output-dir to retain a chosen run in the phase evidence directory.
"""

import argparse
import copy
import itertools
import json
import math
import platform
import statistics
import time
import tracemalloc
from pathlib import Path

from audit_bumblebee import ARCHIVE_SHA, COUNTS, ROOT, sha
from build_wardrobe_proof import ACTIONS, RECIPE, prepare

FIELDS = ("skin", "hair", "eyes", "tops", "bottoms", "shoes")


def coverage_vectors():
    vectors = {tuple(0 for _ in FIELDS)}
    for index, field in enumerate(FIELDS):
        for row in range(COUNTS["body" if field == "skin" else field]):
            values = [0] * 6
            values[index] = row
            vectors.add(tuple(values))
    # A bounded additional matrix for hair, collars, shorts and footwear.
    for hair, top, bottoms, shoes in itertools.product(
        (5, 6, 10, 15, 20, 24), (8, 14, 17, 28), (8, 13), (5, 9)
    ):
        vectors.add((4, hair, 3, top, bottoms, shoes))
    return sorted(vectors)


def measure(archive):
    recipe = json.loads(RECIPE.read_text(encoding="utf-8"))
    timings, stats = [], {}
    for _ in range(7):
        start = time.perf_counter_ns()
        prepare(recipe, archive, stats)
        timings.append((time.perf_counter_ns() - start) / 1_000_000)
    tracemalloc.start()
    try:
        prepare(recipe, archive)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    vectors = coverage_vectors()
    evidence = []
    # Three witnesses preserve the real independence checks in every batch.
    witnesses = [recipe["looks"][0], recipe["looks"][1], recipe["looks"][3]]
    for start in range(0, len(vectors), 5):
        current = copy.deepcopy(recipe)
        current["looks"] = copy.deepcopy(witnesses)
        current["outfitCheck"] = [witnesses[0]["id"], witnesses[1]["id"]]
        current["personCheck"] = [witnesses[0]["id"], witnesses[2]["id"]]
        for index, values in enumerate(vectors[start : start + 5], start):
            current["looks"].append(
                {
                    "id": f"probe-{index}",
                    "name": f"Coverage {index}",
                    "person": dict(zip(FIELDS[:3], values[:3])),
                    "outfit": dict(zip(FIELDS[3:], values[3:])),
                }
            )
        sheets, _, records = prepare(current, archive)
        by_id = {record["id"]: record for record in records}
        for look in current["looks"][3:]:
            record = by_id[look["id"]]
            bounds = [
                box
                for action in record["actions"].values()
                for box in action["frameBounds"]
            ]
            if not all(
                0 < box[0] < box[2] < 32 and 1 <= box[1] < box[3] <= 32
                for box in bounds
            ):
                raise ValueError(f"Possible clipping in coverage case {look['id']}")
            evidence.append(
                {
                    "person": look["person"],
                    "outfit": look["outfit"],
                    "rgbaHashes": {
                        action: sha(sheets[(look["id"], action)].tobytes())
                        for action in ACTIONS
                    },
                    "minimumLabelGapAtLegacyOffset": min(box[1] for box in bounds),
                }
            )
    counts = {
        field: len({values[index] for values in vectors})
        for index, field in enumerate(FIELDS)
    }
    coverage = {
        "archiveSha256": ARCHIVE_SHA,
        "recipeSha256": sha(RECIPE.read_bytes()),
        "caseCount": len(vectors),
        "sourceRowsCovered": counts,
        "framesChecked": len(vectors) * 2 * 16,
        "batchSizeLimit": 8,
        "batchCount": math.ceil(len(vectors) / 5),
        "exhaustiveCombinations": False,
        "visualApproval": False,
        "method": "One-factor coverage of every source row plus a 96-case hair/collar/shorts/shoes risk matrix. Every case covers both actions and all four directions/frames, with independence witnesses in each batch.",
        "cases": evidence,
    }
    measurements = {
        "checkedOn": "2026-11-05",
        "scope": "Offline preparation and encoded/decoded pixel arithmetic; not browser/GPU or physical-device memory",
        "python": platform.python_version(),
        "platform": platform.system(),
        "machine": platform.machine(),
        "archiveSha256": ARCHIVE_SHA,
        "recipeSha256": sha(RECIPE.read_bytes()),
        "preparationRunsMs": timings,
        "medianPreparationMs": statistics.median(timings),
        "minimumPreparationMs": min(timings),
        "maximumPreparationMs": max(timings),
        "pythonTracemallocPeakBytes": peak,
        "tracemallocLimitation": "Python-tracked allocations only; excludes some Pillow native allocations and all browser/GPU resources",
        "preparationStats": stats,
        "sourceCacheScope": "Decoded source sheets are reused only within one bounded prepare call; this is not a persistent production wardrobe cache",
    }
    return coverage, measurements


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive",
        type=Path,
        default=ROOT
        / "art/raw/issue-5-research/bumblebee-customizable-character-pack.zip",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "art/raw/issue-5-research/phase-4"
    )
    args = parser.parse_args()
    coverage, measurements = measure(args.archive)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, record in (
        ("coverage.json", coverage),
        ("preparation-measurements.json", measurements),
    ):
        (args.output_dir / name).write_bytes(
            (json.dumps(record, indent=2) + "\n").encode("utf-8")
        )
    print(
        f"Checked {coverage['caseCount']} cases / {coverage['framesChecked']} frames; median preparation {measurements['medianPreparationMs']:.2f} ms."
    )


if __name__ == "__main__":
    main()
