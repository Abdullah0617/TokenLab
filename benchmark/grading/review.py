"""Create a deterministic, arm-blinded sample for manual grading review."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import random


def export(results: Path, destination: Path, fraction: float, seed: int):
    manifest = json.loads((results / "manifest.json").read_text(encoding="utf-8"))
    schedule = manifest["schedule"]
    rng = random.Random(seed)
    selected = rng.sample(schedule, max(1, round(len(schedule) * fraction)))
    destination.mkdir(parents=True, exist_ok=False)
    packet = []
    mapping = {}
    for task, arm, repetition in selected:
        directory = results / f"{task}-{arm}-{repetition}"
        summary = directory / "summary.json"
        if not summary.exists():
            continue
        row = json.loads(summary.read_text(encoding="utf-8"))
        truth = json.loads((directory / "ground-truth.json").read_text(encoding="utf-8"))
        identifier = hashlib.sha256(f"{seed}:{task}:{arm}:{repetition}".encode()).hexdigest()[:20]
        packet.append({"id": identifier, "answer": row["answer"], "ground_truth": truth})
        mapping[identifier] = str(directory.relative_to(results))
    rng.shuffle(packet)
    (destination / "packet.json").write_text(json.dumps(packet, indent=2), encoding="utf-8")
    (destination / "mapping.json").write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    with (destination / "review.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["id", "score", "reason"])
        writer.writeheader()
        writer.writerows({"id": row["id"], "score": "", "reason": ""} for row in packet)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--fraction", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=20261219)
    args = parser.parse_args()
    if not 0 < args.fraction <= 1:
        parser.error("fraction must be greater than zero and at most one")
    export(args.results, args.destination, args.fraction, args.seed)


if __name__ == "__main__":
    main()
