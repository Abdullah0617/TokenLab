import csv
import json
from argparse import Namespace

from benchmark.grading.manage import apply, export
from benchmark.heldout.freeze import freeze
from benchmark.heldout.planning import plan
from benchmark.heldout.acceptance import decision
from benchmark.heldout.run import freeze_schedule


def test_grading_packet_keeps_arm_and_usage_out(tmp_path):
    results = tmp_path / "results"
    run = results / "dev-00-A3-0"
    run.mkdir(parents=True)
    (run / "summary.json").write_text(json.dumps({
        "arm": "A3", "answer": "Root cause: missing package", "total_tokens": 1000,
    }), encoding="utf-8")
    (run / "ground-truth.json").write_text(json.dumps({
        "repo": "test/repo", "expected": [{"run_id": 1, "proof": "missing package"}],
    }), encoding="utf-8")
    packet = tmp_path / "packet"
    export(results, packet, 1)
    cases = json.loads((packet / "packet.json").read_text(encoding="utf-8"))["cases"]
    assert len(cases) == 1
    assert not {"arm", "total_tokens", "task"} & cases[0].keys()
    scores = packet / "scores.csv"
    with scores.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["id", "score", "reason"])
        writer.writeheader()
        writer.writerow({"id": cases[0]["id"], "score": 1, "reason": "No run identifier"})
    apply(results, packet, scores)
    assert json.loads((run / "summary.json").read_text(encoding="utf-8"))["grading"] == 1


def test_holdout_manifest_hashes_all_cases(tmp_path):
    fixtures = tmp_path / "fixtures"
    grades = tmp_path / "grades"
    fixtures.mkdir()
    grades.mkdir()
    for index in range(35):
        name = f"case-{index}.json"
        repo = f"example/{index}"
        (fixtures / name).write_text(json.dumps({"repo": repo, "runs": []}), encoding="utf-8")
        (grades / name).write_text(json.dumps({"repo": repo, "expected": []}), encoding="utf-8")
    result = tmp_path / "manifest.json"
    freeze(fixtures, grades, result)
    data = json.loads(result.read_text(encoding="utf-8"))
    assert data["fixture_count"] == 35
    assert all(len(case["fixture_sha256"]) == len(case["grade_sha256"]) == 64 for case in data["cases"])


def test_plan_selects_strongest_eligible_arm():
    rows = [
        {"task": task, "arm": arm, "total_tokens": tokens, "grading": 2}
        for task in range(8) for arm, tokens in
        [("A", 150), ("A1", 130), ("A2", 120), ("A3", 75), ("B", 75)]
        for _ in range(3)
    ]
    result = plan(rows)
    assert result["conventional_baseline"] == "A2"
    assert result["deterministic_arm"] == "A3"
    assert result["proposed_heldout_sample_size"] == 35


def test_acceptance_requires_complete_accounting():
    manifest = {"sample_size": 35, "arms": ["A3", "B"], "repetitions": 3,
                "deterministic_arm": "B", "conventional_baseline": "A3", "seed": 1}
    assert decision([], manifest)["decision"] == "incomplete"


def test_acceptance_schedule_is_frozen(tmp_path):
    pool = tmp_path / "pool"
    pool.mkdir()
    cases = [{"id": f"hold-{index}", "fixture_sha256": "a" * 64, "grade_sha256": "b" * 64}
             for index in range(40)]
    (pool / "manifest.json").write_text(json.dumps({"cases": cases}), encoding="utf-8")
    binary = tmp_path / "baseline"
    binary.write_bytes(b"fixture")
    args = Namespace(seed=1, model="test", effort="low", timeout=120,
                     token_ceiling=100000, subscription_ceiling=None, budget_description="test budget")
    plan_data = {"proposed_heldout_sample_size": 35, "conventional_baseline": "A2",
                 "deterministic_arm": "A3"}
    manifest = freeze_schedule(pool, plan_data, tmp_path / "result", args,
                               {"gh": str(binary), "github_mcp": str(binary)})
    assert len(manifest["schedule"]) == 525
    assert len({tuple(item) for item in manifest["schedule"]}) == 525
    assert len(manifest["cases"]) == 35
