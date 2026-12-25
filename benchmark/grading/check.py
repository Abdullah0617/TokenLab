"""Conservative reproducible evidence checks for synthetic pilot answers."""
import argparse
import json
from pathlib import Path
import re


def grade(answer, truth, successful):
    if not successful or not answer.strip():
        return 0, "Execution failed or returned no answer."
    expected = truth["expected"]
    if not expected:
        if re.search(r"\b(no|zero|0|none)\b", answer, re.I):
            return 2, "Correctly reports no unsuccessful runs."
        return 1, "Empty result is not clearly reported."
    normalized_answer = answer.replace("\\", "").replace("`", "").lower()
    supported = 0
    partial = 0
    for item in expected:
        has_id = str(item["run_id"]) in answer
        if item.get("unavailable"):
            unavailable = re.search(r"unavailable|404|403|could not|couldn.t|missing|not (?:available|accessible)",
                                    answer, re.I)
            supported += bool(has_id and unavailable)
            partial += bool(has_id)
        else:
            proof = item["proof"].replace("\\", "").replace("`", "").lower()
            has_proof = proof in normalized_answer
            supported += bool(has_id and has_proof)
            partial += bool(has_id or has_proof)
    if supported == len(expected):
        return 2, "All run IDs and original proof strings are present."
    if supported or partial:
        return 1, f"Evidence matched {supported} of {len(expected)} expected runs."
    return 0, "No expected run identifiers or proof strings matched."


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    counts = {}
    for path in sorted(args.results.glob("*/summary.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        truth = json.loads((path.parent / "ground-truth.json").read_text(encoding="utf-8"))
        score, reason = grade(data["answer"], truth, data["status"] == "completed")
        counts[score] = counts.get(score, 0) + 1
        if args.apply:
            data["grading"] = score
            data["grading_reason"] = reason
            data["grading_method"] = "literal evidence check; requires independent review"
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
