"""Evaluate frozen comparisons only when the independent experiment is complete."""
import argparse
import json
from pathlib import Path

from benchmark.analysis import compare, summarize


def decision(rows, manifest):
    size = manifest["sample_size"]
    expected = size * len(manifest["arms"]) * manifest["repetitions"]
    arms = {arm: summarize([row for row in rows if row["arm"] == arm])
            for arm in manifest["arms"] if any(row["arm"] == arm for row in rows)}
    status = {
        "expected_executions": expected, "observed_executions": len(rows), "arms": arms,
        "cost_or_quota_guardrail": "unevaluated",
    }
    if len(rows) != expected or any(value["measured"] != value["runs"] or
                                    value["graded"] != value["runs"] for value in arms.values()):
        status["decision"] = "incomplete"
        return status
    h1 = compare(rows, manifest["deterministic_arm"], manifest["conventional_baseline"],
                 seed=manifest["seed"])
    h2 = compare(rows, "B", "A3", seed=manifest["seed"])
    status.update({"h1": h1, "h2": h2})
    if not all(item["complete_pair_accounting"] and item["tasks"] == size for item in (h1, h2)):
        status["decision"] = "incomplete"
        return status
    h1_pass = (h1["one_sided_savings_lower95"] >= 0.20 and
               h1["one_sided_accuracy_lower95"] > -0.3)
    interval = h2["token_ratio_ci90"]
    h2_pass = (interval[0] >= 0.90 and interval[1] <= 1.10 and
               h2["one_sided_accuracy_lower95"] > -0.3)
    status["h1_statistical_endpoints_pass"] = h1_pass
    status["h2_statistical_endpoints_pass"] = h2_pass
    status["decision"] = "statistical_endpoints_pass_cost_unevaluated" if h1_pass and h2_pass else "hypotheses_not_established"
    for label, comparison in (("h1", h1), ("h2", h2)):
        candidate = arms[comparison["candidate"]]
        baseline = arms[comparison["baseline"]]
        status[label + "_operational_guardrails"] = {
            "retrieval_rate_below_20_percent": candidate["evidence_retrieval_rate"] < 0.2,
            "median_time_within_110_percent": candidate["median_elapsed_seconds"] <=
            baseline["median_elapsed_seconds"] * 1.1,
        }
    return status


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.results / "manifest.json").read_text(encoding="utf-8"))
    rows = [json.loads(path.read_text(encoding="utf-8"))
            for path in args.results.glob("*/summary.json")]
    print(json.dumps(decision(rows, manifest), indent=2))


if __name__ == "__main__":
    main()
