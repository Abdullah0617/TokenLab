"""Compare recorded arm-blinded reviews with the frozen primary scores."""
import argparse
import csv
import json
from pathlib import Path


def compare_review(results: Path, review: Path, scores: Path) -> dict:
    mapping = json.loads((review / "mapping.json").read_text(encoding="utf-8"))
    with scores.open(encoding="utf-8", newline="") as stream:
        entries = list(csv.DictReader(stream))
    if len(entries) != len(mapping) or {row["id"] for row in entries} != set(mapping):
        raise ValueError("Review IDs must match the exported sample exactly")
    disagreements = []
    for row in entries:
        score = int(row["score"])
        if score not in (0, 1, 2) or not row["reason"].strip():
            raise ValueError("Each review requires a valid score and reason")
        summary = json.loads(
            (results / mapping[row["id"]] / "summary.json").read_text(encoding="utf-8")
        )
        if score != summary["grading"]:
            disagreements.append({"id": row["id"], "primary": summary["grading"],
                                  "review": score})
    return {"reviewed": len(entries), "agreements": len(entries) - len(disagreements),
            "disagreements": disagreements}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("scores", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare_review(args.results, args.review, args.scores), indent=2))


if __name__ == "__main__":
    main()
