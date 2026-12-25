"""Create anonymous grading packets and apply independently recorded scores."""
import argparse
import csv
import json
from pathlib import Path
import random
import secrets


RUBRIC = {
    "2": "Correct diagnosis for all relevant runs, supported by original evidence, or correctly states missing evidence/empty results.",
    "1": "Partial diagnosis or missing supporting evidence.",
    "0": "Incorrect, unsupported, or failed completion.",
}


def export(results: Path, destination: Path, seed: int):
    destination.mkdir(parents=True, exist_ok=False)
    cases = []
    mapping = {}
    paths = sorted(results.glob("*/summary.json"))
    random.Random(seed).shuffle(paths)
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        truth = json.loads((path.parent / "ground-truth.json").read_text(encoding="utf-8"))
        identifier = secrets.token_hex(12)
        cases.append({"id": identifier, "answer": data["answer"], "ground_truth": truth})
        mapping[identifier] = str(path.relative_to(results))
    (destination / "packet.json").write_text(
        json.dumps({"rubric": RUBRIC, "cases": cases}, indent=2), encoding="utf-8"
    )
    (destination / "private-mapping.json").write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    with (destination / "scores.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["id", "score", "reason"])
        writer.writeheader()
        writer.writerows({"id": item["id"], "score": "", "reason": ""} for item in cases)


def apply(results: Path, packet: Path, scores: Path):
    mapping = json.loads((packet / "private-mapping.json").read_text(encoding="utf-8"))
    observed = {}
    with scores.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["id"]
            if key not in mapping or key in observed:
                raise ValueError("unexpected or duplicate grading identifier")
            score = int(row["score"])
            if score not in {0, 1, 2} or not row["reason"].strip():
                raise ValueError("all grades require a score of 0–2 and justification")
            observed[key] = (score, row["reason"])
    if observed.keys() != mapping.keys():
        raise ValueError("missing grades")
    for key, (score, reason) in observed.items():
        path = results / mapping[key]
        data = json.loads(path.read_text(encoding="utf-8"))
        data["grading"] = score
        data["grading_reason"] = reason
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("export")
    create.add_argument("results", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--seed", type=int, default=20261218)
    load = sub.add_parser("apply")
    load.add_argument("results", type=Path)
    load.add_argument("packet", type=Path)
    load.add_argument("scores", type=Path)
    args = parser.parse_args()
    if args.action == "export":
        export(args.results, args.destination, args.seed)
    else:
        apply(args.results, args.packet, args.scores)


if __name__ == "__main__":
    main()
