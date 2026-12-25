"""Paired task-level analysis for completed and graded benchmark trials."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import random
import statistics


def percentile(values, probability):
    ordered = sorted(values)
    index = (len(ordered) - 1) * probability
    low = math.floor(index)
    high = math.ceil(index)
    return ordered[low] + (ordered[high] - ordered[low]) * (index - low)


def summarize(rows):
    measured = [row for row in rows if row.get("total_tokens") is not None]
    graded = [row for row in rows if row.get("grading") in {0, 1, 2}]
    correct = sum(row["grading"] == 2 for row in graded)
    tokens = sum(row["total_tokens"] for row in measured)
    return {
        "runs": len(rows), "measured": len(measured), "graded": len(graded),
        "failed": sum(row["status"] != "completed" for row in rows),
        "observed_tokens": tokens if measured else None,
        "mean_score": statistics.mean(row["grading"] for row in graded) if graded else None,
        "correct_diagnoses": correct if len(graded) == len(rows) else None,
        "tokens_per_correct_diagnosis": tokens / correct if correct and
            len(measured) == len(graded) == len(rows) else None,
        "median_elapsed_seconds": statistics.median(row["elapsed_seconds"] for row in rows),
        "evidence_retrieval_rate": sum(row["evidence_calls"] > 0 for row in rows) / len(rows),
    }


def compare(rows, candidate, baseline, seed=20261218, samples=10000):
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["task"], row["arm"])].append(row)
    tasks = sorted({task for task, arm in grouped if arm in {candidate, baseline}})
    ratios = []
    differences = []
    for task in tasks:
        left, right = grouped[(task, candidate)], grouped[(task, baseline)]
        if not left or not right or len(left) != len(right):
            continue
        if all(row.get("total_tokens") not in (None, 0) for row in left + right):
            ratios.append(math.log(
                statistics.mean(row["total_tokens"] for row in left) /
                statistics.mean(row["total_tokens"] for row in right)
            ))
        if all(row.get("grading") in {0, 1, 2} for row in left + right):
            differences.append(statistics.mean(row["grading"] for row in left) -
                               statistics.mean(row["grading"] for row in right))
    result = {
        "candidate": candidate, "baseline": baseline, "tasks": len(tasks),
        "token_paired_tasks": len(ratios), "accuracy_paired_tasks": len(differences),
    }
    rng = random.Random(seed)
    if ratios:
        ratio = math.exp(statistics.mean(ratios))
        result.update({"geometric_token_ratio": ratio, "token_savings": 1 - ratio})
        if len(ratios) == len(tasks) and len(ratios) >= 2:
            draws = [math.exp(statistics.mean(rng.choices(ratios, k=len(ratios)))) for _ in range(samples)]
            result["token_ratio_ci90"] = [percentile(draws, 0.05), percentile(draws, 0.95)]
            result["one_sided_savings_lower95"] = 1 - percentile(draws, 0.95)
    if differences:
        result["mean_accuracy_difference"] = statistics.mean(differences)
        if len(differences) == len(tasks) and len(differences) >= 2:
            draws = [statistics.mean(rng.choices(differences, k=len(differences))) for _ in range(samples)]
            result["one_sided_accuracy_lower95"] = percentile(draws, 0.05)
    result["complete_pair_accounting"] = bool(tasks) and len(ratios) == len(differences) == len(tasks)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("--candidate", default="B")
    parser.add_argument("--baseline", default="A3")
    args = parser.parse_args()
    manifest = json.loads((args.results / "manifest.json").read_text(encoding="utf-8"))
    rows = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(args.results.glob("*/summary.json"))
    ]
    arms = sorted({row["arm"] for row in rows})
    result = {
        "development_only": manifest.get("development_only", True),
        "expected_runs": len(manifest["schedule"]), "observed_runs": len(rows),
        "arms": {arm: summarize([row for row in rows if row["arm"] == arm]) for arm in arms},
        "comparison": compare(rows, args.candidate, args.baseline),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
