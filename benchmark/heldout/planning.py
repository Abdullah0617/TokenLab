"""Freeze comparator selection and estimate held-out sample size from pilot data."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import statistics


def aggregates(rows):
    grouped = defaultdict(list)
    for row in rows:
        if row.get("total_tokens") is None or row.get("grading") not in {0, 1, 2}:
            raise ValueError("every pilot trial must have measured usage and an adjudicated grade")
        grouped[(row["arm"], row["task"])].append(row)
    result = {}
    tasks = sorted({task for _, task in grouped})
    arms = sorted({arm for arm, _ in grouped})
    for arm in arms:
        result[arm] = {}
        for task in tasks:
            attempts = grouped[(arm, task)]
            if len(attempts) != 3:
                raise ValueError("three repetitions are required for each paired pilot task")
            result[arm][task] = {
                "tokens": statistics.mean(attempt["total_tokens"] for attempt in attempts),
                "grade": statistics.mean(attempt["grading"] for attempt in attempts),
            }
    return result


def selection(arms, candidates):
    missing = set(candidates) - arms.keys()
    if missing:
        raise ValueError(f"missing comparator arms: {sorted(missing)}")
    scores = {arm: statistics.mean(item["grade"] for item in arms[arm].values()) for arm in candidates}
    best = max(scores.values())
    eligible = [arm for arm in candidates if scores[arm] >= best - 0.3]
    return min(eligible, key=lambda arm: (
        statistics.geometric_mean(item["tokens"] for item in arms[arm].values()),
        -scores[arm], arm,
    ))


def paired(arms, candidate, baseline, metric):
    if metric == "tokens":
        return [math.log(arms[candidate][task]["tokens"] / arms[baseline][task]["tokens"])
                for task in arms[candidate]]
    return [arms[candidate][task]["grade"] - arms[baseline][task]["grade"]
            for task in arms[candidate]]


def required_n(differences, threshold, direction, power=0.8):
    mean = statistics.mean(differences)
    margin = (mean - threshold) * direction
    if margin <= 0:
        return None
    stdev = statistics.stdev(differences)
    normal = statistics.NormalDist()
    return max(35, math.ceil(((normal.inv_cdf(0.95) + normal.inv_cdf(power)) * stdev / margin) ** 2))


def plan(rows):
    arms = aggregates(rows)
    if len(next(iter(arms.values()))) != 8:
        raise ValueError("the protocol requires eight pilot tasks")
    baseline = selection(arms, ["A", "A1", "A2"])
    deterministic = selection(arms, ["A3", "B"])
    h1_tokens = paired(arms, deterministic, baseline, "tokens")
    h1_accuracy = paired(arms, deterministic, baseline, "grade")
    h2_tokens = paired(arms, "B", "A3", "tokens")
    h2_accuracy = paired(arms, "B", "A3", "grade")
    sizes = {
        "h1_savings": required_n(h1_tokens, math.log(0.8), -1),
        "h1_accuracy": required_n(h1_accuracy, -0.3, 1),
        "h2_lower_equivalence": required_n(h2_tokens, math.log(0.9), 1, 0.9),
        "h2_upper_equivalence": required_n(h2_tokens, math.log(1.1), -1, 0.9),
        "h2_accuracy": required_n(h2_accuracy, -0.3, 1),
    }
    finite_sizes = [size for size in sizes.values() if size is not None]
    return {
        "conventional_baseline": baseline, "deterministic_arm": deterministic,
        "estimated_requirements": sizes,
        "proposed_heldout_sample_size": max([35, *finite_sizes]),
        "unattainable_pilot_endpoints": [name for name, size in sizes.items() if size is None],
        "pilot_geometric_ratio_h1": math.exp(statistics.mean(h1_tokens)),
        "pilot_geometric_ratio_h2": math.exp(statistics.mean(h2_tokens)),
        "pilot_mean_score_difference_h1": statistics.mean(h1_accuracy),
        "pilot_mean_score_difference_h2": statistics.mean(h2_accuracy),
        "mean_observed_tokens_per_execution": statistics.mean(row["total_tokens"] for row in rows),
        "method": "normal approximation using paired pilot standard deviations; H1 one-sided 80% power, H2 each equivalence bound 90% power",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pilot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = [json.loads(path.read_text(encoding="utf-8")) for path in args.pilot.glob("*/summary.json")]
    result = plan(rows)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
