"""Generate and freeze a novel synthetic acceptance pool without printing cases."""
import argparse
import json
from pathlib import Path
import random
import secrets

from .freeze import freeze


# Each format uses randomized repository-specific identifiers so the proof
# strings in acceptance cases are distinct from development examples.
ERRORS = [
    ("maven", "ERROR Failed to resolve artifact com.example:{name}:jar:{version}"),
    ("cargo", "error[E0432]: unresolved import `{name}::settings`"),
    ("pytest", "AssertionError: {name} expected {expected}, observed {actual}"),
    ("deploy", "Error: service account {name} lacks permission deployments.create"),
    ("docker", "failed to solve: {name}:{version}: manifest unknown"),
    ("database", "SQLSTATE 42P01: relation {name} does not exist"),
    ("typescript", "error TS2307: Cannot find module '@services/{name}'"),
    ("storage", "fatal: write {name}: no space left on device"),
    ("network", "TimeoutError: connection to {name}.internal:{port} timed out"),
    ("startup", "FATAL missing required configuration {name}_ENDPOINT"),
    ("test", "FAIL {name} returned HTTP {actual}, expected HTTP {expected}"),
    ("lint", "error: forbidden import {name} in worker source module"),
]


def make_run(rng: random.Random, repo: str, run_id: int, index: int, unavailable=False):
    label, template = ERRORS[index % len(ERRORS)]
    name = "service_" + format(rng.getrandbits(32), "08x")
    actual = rng.choice([400, 401, 403, 404, 500, 503])
    expected = rng.choice([200, 201, 204])
    proof = template.format(name=name, version=f"{rng.randrange(2, 10)}.{rng.randrange(0, 40)}.0",
                            actual=actual, expected=expected, port=rng.randrange(1000, 30000))
    attempt = rng.choice([1, 1, 2, 3])
    conclusion = "timed_out" if label == "network" else "startup_failure" if label == "startup" else "failure"
    log_lines = [f"2026-11-01T08:00:00Z {name} build phase {step} complete"
                 for step in range(rng.randrange(80, 1600))]
    if index % 7 == 0:
        log_lines *= 8
    position = [0, len(log_lines) // 2, len(log_lines)][index % 3]
    log_lines.insert(position, proof)
    log_lines.append("##[error]Process completed with exit code 1")
    filename = f"pipeline/{rng.randrange(1, 6)}_{label}.txt"
    job_id = run_id * 10
    run = {
        "metadata": {"id": run_id, "run_attempt": attempt, "status": "completed",
                     "conclusion": conclusion, "head_branch": "main", "name": "CI",
                     "html_url": f"https://github.com/{repo}/actions/runs/{run_id}"},
        "jobs": [{"id": job_id, "name": "pipeline", "status": "completed",
                  "conclusion": conclusion, "steps": [
                      {"name": label, "number": 2, "conclusion": conclusion}]}],
        "files": {filename: "\n".join(log_lines)},
    }
    if unavailable:
        run["logs_error"] = rng.choice([403, 404])
        answer = {"run_id": run_id, "proof": None, "unavailable": True}
    else:
        answer = {"run_id": run_id, "proof": proof, "file": filename, "line": position + 1}
    return run, answer


def generate(root: Path, count: int):
    if count < 35:
        raise ValueError("holdout pool requires at least 35 cases")
    root.mkdir(parents=True, exist_ok=False)
    fixtures = root / "fixtures"
    grades = root / "grades"
    fixtures.mkdir()
    grades.mkdir()
    seed = secrets.randbits(128)
    rng = random.Random(seed)
    for index in range(count):
        identifier = f"hold-{index:03d}-{rng.getrandbits(32):08x}"
        repo = "acceptance/" + identifier
        run_id = 80000 + index * 10
        succeeded = {"metadata": {"id": run_id - 1, "run_attempt": 1,
                                  "status": "completed", "conclusion": "success",
                                  "name": "CI", "head_branch": "main",
                                  "html_url": f"https://github.com/{repo}/actions/runs/{run_id - 1}"},
                     "jobs": [], "files": {}}
        runs = [succeeded]
        expected = []
        if index % 13 != 0:
            for offset in range(1 + int(index % 4 == 0) + int(index % 9 == 0)):
                run, grade = make_run(rng, repo, run_id + offset, index + offset,
                                      unavailable=index % 11 == 0 and offset == 0)
                runs.append(run)
                expected.append(grade)
        if index % 5 == 0:
            active = {**succeeded, "metadata": {**succeeded["metadata"],
                      "id": run_id + 8, "status": "in_progress", "conclusion": None}}
            runs.insert(0, active)
        fixture = {"repo": repo, "runs": runs, "page_size": rng.choice([1, 2, 100])}
        if index % 6 == 0:
            fixture["transient"] = {f"/repos/{repo}/actions/runs": [429]}
        (fixtures / (identifier + ".json")).write_text(json.dumps(fixture), encoding="utf-8")
        (grades / (identifier + ".json")).write_text(
            json.dumps({"repo": repo, "expected": expected}), encoding="utf-8")
    freeze(fixtures, grades, root / "manifest.json")
    (root / "generation.json").write_text(json.dumps({
        "seed": str(seed), "count": count, "purpose": "novel synthetic acceptance pool",
        "generator": "benchmark.heldout.generate",
    }, indent=2), encoding="utf-8")
    print(f"Frozen {count} synthetic cases at {root}; no performance evaluation has run.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--count", type=int, default=60)
    args = parser.parse_args()
    generate(args.directory, args.count)


if __name__ == "__main__":
    main()
