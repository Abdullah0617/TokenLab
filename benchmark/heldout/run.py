"""Run a frozen independent acceptance schedule with explicit budget controls."""
import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import random
import secrets
import subprocess
import sys
import time

from benchmark.replay import replay
from benchmark.runner import ARMS, INSTRUCTIONS, ROOT, implementation_hash, mcp_config, summarize_trace


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_case(pool: Path, case: dict):
    path = pool / "fixtures" / (case["id"] + ".json")
    if sha256(path) != case["fixture_sha256"]:
        raise ValueError("frozen fixture changed")
    return json.loads(path.read_text(encoding="utf-8"))


def grade_case(pool: Path, case: dict):
    path = pool / "grades" / (case["id"] + ".json")
    if sha256(path) != case["grade_sha256"]:
        raise ValueError("frozen grading data changed")
    return json.loads(path.read_text(encoding="utf-8"))


def execute(case, fixture, arm, repetition, destination, manifest, binaries):
    directory = destination / f"{case['id']}-{arm}-{repetition}"
    directory.mkdir(exist_ok=False)
    working = directory / "work"
    working.mkdir()
    started = time.monotonic()
    with replay(fixture) as mock:
        local_env = {
            "TOKENLAB_API_URL": mock.url, "TOKENLAB_REPOS": fixture["repo"],
            "TOKENLAB_GITHUB_TOKEN": "replay-only-token", "TOKENLAB_SESSION": secrets.token_hex(16),
            "TOKENLAB_EVIDENCE_DIR": str(working / "evidence"),
            "TOKENLAB_TOKENIZER_CACHE": str(ROOT / ".tokenlab" / "tokenizer"),
            "PYTHONPATH": str(ROOT),
        }
        env = {**os.environ, **local_env,
               "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""),
               "GH_TOKEN": "replay-only-token", "GITHUB_TOKEN": "replay-only-token",
               "GH_ENTERPRISE_TOKEN": "replay-only-token", "GITHUB_ENTERPRISE_TOKEN": "replay-only-token",
               "GITHUB_PERSONAL_ACCESS_TOKEN": "replay-only-token",
               "GH_CONFIG_DIR": str(working / "gh-config")}
        args = ["codex", "exec", "--json", "--ephemeral", "--ignore-user-config",
                "--skip-git-repo-check", "--approve-for-me", "--cd", str(working),
                "--model", manifest["model"],
                "-c", "model_reasoning_effort=" + json.dumps(manifest["effort"])]
        if arm == "B":
            args += mcp_config("tokenlab", sys.executable, ["-m", "tokenlab.server"], local_env)
        if arm == "A":
            args += mcp_config("github", binaries["github_mcp"], ["stdio", "--toolsets", "actions", "--read-only"], {
                "GITHUB_PERSONAL_ACCESS_TOKEN": "replay-only-token", "GITHUB_HOST": mock.url,
            })
        instruction = INSTRUCTIONS[arm]
        if arm == "A1":
            instruction += (f" GitHub CLI path: {binaries['gh']}. Use gh api with absolute URLs starting "
                            f"with {mock.url}/repos/. For job logs, use the absolute job logs endpoint.")
        if arm == "A2":
            instruction += f" Base URL: {mock.url}. Use replay-only-token if credentials are required."
        args.append(
            f"Investigate up to five latest completed unsuccessful GitHub Actions runs in {fixture['repo']}. "
            "Identify the root cause of each failure and quote supporting evidence with run IDs. "
            "If evidence is unavailable, state that clearly. Only access the supplied fixture. "
            + instruction
        )
        code = None
        try:
            result = subprocess.run(args, cwd=working, env=env, text=True, encoding="utf-8",
                                    errors="replace", stdin=subprocess.DEVNULL, capture_output=True,
                                    timeout=manifest["timeout"])
            stdout, stderr, code = result.stdout, result.stderr, result.returncode
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", "replace")
            stderr = "execution timed out"
        except OSError as exc:
            stdout, stderr = "", str(exc)
        (directory / "trace.jsonl").write_text(stdout, encoding="utf-8")
        (directory / "stderr.txt").write_text(stderr, encoding="utf-8")
        summary = summarize_trace(stdout.splitlines())
        summary.update({
            "task": case["id"], "arm": arm, "repetition": repetition,
            "returncode": code, "requests": mock.requests,
            "fixture_sha256": case["fixture_sha256"],
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "status": "completed" if code == 0 and summary["answer"] and mock.requests else "failed",
            "grading": None,
        })
        (directory / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def freeze_schedule(pool, plan, output, args, binaries):
    pool_manifest = json.loads((pool / "manifest.json").read_text(encoding="utf-8"))
    size = plan["proposed_heldout_sample_size"]
    if size is None:
        raise ValueError("pilot did not establish an effect suitable for the planned sample-size calculation")
    if size > len(pool_manifest["cases"]):
        raise ValueError("held-out pool is too small for the pilot-based estimate")
    if size < 35:
        raise ValueError("sample size must be at least 35")
    cases = list(pool_manifest["cases"])
    rng = random.Random(args.seed)
    rng.shuffle(cases)
    cases = cases[:size]
    schedule = [(case["id"], arm, rep) for case in cases for arm in ARMS for rep in range(3)]
    rng.shuffle(schedule)
    manifest = {
        "cases": cases, "schedule": schedule, "sample_size": size, "arms": ARMS,
        "repetitions": 3, "seed": args.seed, "model": args.model, "effort": args.effort,
        "timeout": args.timeout, "development_only": False,
        "token_ceiling": args.token_ceiling, "subscription_ceiling": args.subscription_ceiling,
        "approved_budget_description": args.budget_description,
        "conventional_baseline": plan["conventional_baseline"],
        "deterministic_arm": plan["deterministic_arm"],
        "dataset_sha256": sha256(pool / "manifest.json"),
        "implementation_sha256": implementation_hash(),
        "runner_sha256": sha256(Path(__file__)),
        "binary_hashes": {name: sha256(Path(path)) for name, path in binaries.items()},
        "dependencies": {name: version(name) for name in ("mcp", "httpx", "tiktoken")},
    }
    output.mkdir(parents=True, exist_ok=False)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("pool", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", default="low")
    parser.add_argument("--seed", type=int, default=20261218)
    parser.add_argument("--timeout", type=int, default=150)
    budget = parser.add_mutually_exclusive_group(required=True)
    budget.add_argument("--token-ceiling", type=int)
    budget.add_argument("--subscription-ceiling", type=int,
                        help="Externally monitored shared subscription percentage")
    parser.add_argument("--budget-description", required=True)
    parser.add_argument("--gh", required=True)
    parser.add_argument("--github-mcp", required=True)
    parser.add_argument("--max-runs", type=int)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if (args.token_ceiling is not None and args.token_ceiling <= 0) or (args.max_runs is not None and args.max_runs <= 0):
        parser.error("token ceiling and maximum execution batch must be positive")
    if args.subscription_ceiling is not None and (
        not 1 <= args.subscription_ceiling <= 100 or args.max_runs is None
    ):
        parser.error("subscription ceiling requires an externally monitored bounded execution batch")
    pool, output = args.pool.resolve(), args.output.resolve()
    binaries = {"gh": str(Path(args.gh).resolve()), "github_mcp": str(Path(args.github_mcp).resolve())}
    if args.resume:
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        if (manifest["implementation_sha256"] != implementation_hash() or
                manifest["runner_sha256"] != sha256(Path(__file__)) or
                manifest["dataset_sha256"] != sha256(pool / "manifest.json") or
                manifest["binary_hashes"] != {name: sha256(Path(path)) for name, path in binaries.items()}):
            parser.error("frozen implementation, runner, dataset or baseline binary changed")
        if (args.token_ceiling != manifest["token_ceiling"] or
                args.subscription_ceiling != manifest["subscription_ceiling"]):
            parser.error("budget differs from the frozen schedule")
    else:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        manifest = freeze_schedule(pool, plan, output, args, binaries)
    cases = {case["id"]: case for case in manifest["cases"]}
    previous = [json.loads(path.read_text(encoding="utf-8")) for path in output.glob("*/summary.json")]
    if any(row["total_tokens"] is None for row in previous):
        parser.error("prior usage is incomplete; study remains incomplete")
    total = sum(row["total_tokens"] for row in previous)
    executed = 0
    for identifier, arm, repetition in manifest["schedule"]:
        run_dir = output / f"{identifier}-{arm}-{repetition}"
        if (run_dir / "summary.json").is_file():
            continue
        if run_dir.exists():
            print(f"Interrupted execution preserved: {run_dir}")
            break
        if ((manifest["token_ceiling"] is not None and total >= manifest["token_ceiling"]) or
                (args.max_runs is not None and executed >= args.max_runs)):
            print("Budget or execution batch boundary reached; study remains incomplete.")
            break
        case = cases[identifier]
        result = execute(case, load_case(pool, case), arm, repetition, output, manifest, binaries)
        # Release grading data only after that execution terminates.
        (run_dir / "ground-truth.json").write_text(json.dumps(grade_case(pool, case), indent=2), encoding="utf-8")
        executed += 1
        if result["total_tokens"] is None:
            print("Usage is unavailable; study remains incomplete.")
            break
        total += result["total_tokens"]
        print(json.dumps({"case": identifier, "arm": arm, "status": result["status"],
                          "total_tokens": result["total_tokens"], "cumulative_tokens": total}), flush=True)


if __name__ == "__main__":
    main()
