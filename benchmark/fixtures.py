"""Development cases. Grading answers live separately from replay data."""
from pathlib import Path
import json


CASE_ERRORS = [
    ("install", "npm ERR! code ERESOLVE: incompatible dependency react@19"),
    ("lint", "src/app.ts:14:7 error unused variable accountId"),
    ("compile", "error TS2322: Type string is not assignable to type number"),
    ("test", "AssertionError: expected status 201, received 500"),
    ("startup", "Fatal: required environment variable DATABASE_URL is missing"),
    ("timeout", "Connection to migration service timed out after 30 seconds"),
    ("database", "psycopg.OperationalError: connection refused on port 5432"),
    ("permission", "Error: Permission denied writing /opt/build/cache"),
    ("test", "FAILED tests/test_checkout.py::test_tax_rounding - expected 10.01 got 10.00"),
    ("install", "pip: ERROR: No matching distribution found for cryptography==99.0"),
    ("build", "fatal error: openssl/ssl.h: No such file or directory"),
    ("test", "TimeoutError: worker did not respond to health check"),
    ("migration", "SQLSTATE 23505: duplicate key value violates unique constraint user_email_key"),
    ("lint", "ESLint: Parsing error: Unexpected token export"),
    ("startup", "Error: address already in use 127.0.0.1:8080"),
    ("compile", "ModuleNotFoundError: No module named 'yaml'"),
    ("network", "Error: TLS certificate verify failed for dependencies.example.invalid"),
    ("test", "AssertionError: expected 3 records, found 2 after transaction"),
    ("build", "fatal: unable to create file: No space left on device"),
    ("startup", "Error: required configuration deployment.region was not provided"),
]


def development_case(index: int) -> tuple[dict, dict]:
    kind, error = CASE_ERRORS[index]
    repo = f"replay/dev-{index:02d}"
    run_id = 1000 + index
    attempt = 2 if index % 3 == 0 else 1
    filler = "\n".join(f"2026-12-01T00:00:00Z Progress stage {step}: completed" for step in range(250 + index * 20))
    if index % 3 == 0:
        log = error + "\n" + filler
    elif index % 3 == 1:
        log = filler[:len(filler)//2] + "\n" + error + "\n" + filler[len(filler)//2:]
    else:
        log = filler + "\n" + error
    log += "\n##[error]Process completed with exit code 1"
    run = {
        "metadata": {"id": run_id, "run_attempt": attempt, "status": "completed",
                     "conclusion": "failure", "head_branch": "main", "name": "CI",
                     "html_url": f"https://github.com/{repo}/actions/runs/{run_id}"},
        "jobs": [{"id": run_id * 10, "name": "build", "status": "completed",
                  "conclusion": "failure",
                  "steps": [{"name": kind, "number": 2, "conclusion": "failure"}]}],
        "files": {f"build/2_{kind}.txt": log},
    }
    success = {
        "metadata": {**run["metadata"], "id": run_id + 10000, "conclusion": "success"},
        "jobs": [], "files": {},
    }
    fixture = {"repo": repo, "page_size": 1 if index % 4 == 0 else 100, "runs": [success, run]}
    answer = {"repo": repo, "run_id": run_id, "root_cause": error, "expected_kind": kind}
    answer["expected"] = [{"run_id": run_id, "proof": error}]
    if index in {8, 14}:
        second_error = "Error: failed to upload coverage report because the bucket does not exist"
        second = {
            "metadata": {**run["metadata"], "id": run_id + 100,
                         "html_url": f"https://github.com/{repo}/actions/runs/{run_id + 100}"},
            "jobs": [{"id": (run_id + 100) * 10, "name": "coverage", "status": "completed",
                      "conclusion": "failure", "steps": [
                          {"name": "upload", "number": 1, "conclusion": "failure"}]}],
            "files": {"coverage/1_upload.txt": second_error + "\n##[error]Process completed with exit code 1"},
        }
        fixture["runs"].append(second)
        answer["expected"].append({"run_id": run_id + 100, "proof": second_error})
    if index in {5, 11}:
        run["metadata"]["conclusion"] = "timed_out"
        run["jobs"][0]["conclusion"] = "timed_out"
    if index in {4, 19}:
        run["metadata"]["conclusion"] = "startup_failure"
    if index in {12, 18}:
        run["logs_error"] = 404
        answer["expected"] = [{"run_id": run_id, "proof": None, "unavailable": True}]
    if index == 16:
        fixture["runs"] = [success]
        answer["expected"] = []
    if index == 19:
        run["files"] = {f"build/2_{kind}.txt": filler * 15 + "\n" + error}
    return fixture, answer


def write_development(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    for index in range(20):
        fixture, answer = development_case(index)
        (directory / f"dev-{index:02d}.json").write_text(json.dumps(fixture), encoding="utf-8")
        (directory / f"dev-{index:02d}.grade.json").write_text(json.dumps(answer), encoding="utf-8")

