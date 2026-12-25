"""Run isolated, matched Codex tasks and preserve raw usage traces."""
import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import random
import secrets
import shutil
import subprocess
import sys
import time

from .fixtures import development_case
from .replay import replay


ROOT = Path(__file__).resolve().parents[1]
ARMS = ("A", "A1", "A2", "A3", "B")
INSTRUCTIONS = {
    "A": "Use only the configured GitHub MCP Actions tools to retrieve data.",
    "A1": "Use the provided GitHub CLI executable and local shell filtering to retrieve data.",
    "A2": "Write and execute your own Python script against the supplied replay GitHub API.",
    "A3": "Use the TokenLab CLI: python -m tokenlab.cli failed-workflows REPO --limit 5. "
          "For original evidence use python -m tokenlab.cli get-evidence REF --offset N --limit 30.",
    "B": "Use the configured TokenLab MCP tools failed_workflows and get_evidence.",
}


def implementation_hash():
    digest = hashlib.sha256()
    paths = sorted((ROOT / "tokenlab").glob("*.py")) + sorted((ROOT / "benchmark").glob("*.py"))
    for path in paths:
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def summarize_trace(lines: list[str]) -> dict:
    usage = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0}
    answers = []
    failures = []
    completed = 0
    tool_calls = 0
    evidence_calls = 0
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "turn.completed":
            completed += 1
            counts = event.get("usage") or {}
            if not all(isinstance(counts.get(field), int) for field in ("input_tokens", "output_tokens")):
                failures.append("completed turn omitted usage")
            for key in usage:
                value = counts.get(key, 0)
                if isinstance(value, int):
                    usage[key] += value
        elif kind in ("turn.failed", "error"):
            failures.append(str(event.get("message") or event.get("error") or kind)[:1000])
        elif kind == "item.completed":
            item = event.get("item", {})
            if item.get("type") == "agent_message":
                answers.append(item.get("text", ""))
            elif item.get("type") in {"command_execution", "mcp_tool_call", "web_search"}:
                tool_calls += 1
                if "get_evidence" in str(item.get("tool", "")) or "get-evidence" in str(item.get("command", "")):
                    evidence_calls += 1
    measurable = completed > 0 and usage["input_tokens"] > 0 and not any(
        "omitted usage" in failure for failure in failures
    )
    return {
        "usage": usage if measurable else None,
        "total_tokens": usage["input_tokens"] + usage["output_tokens"] if measurable else None,
        "answer": answers[-1] if answers else "",
        "tool_calls": tool_calls, "evidence_calls": evidence_calls,
        "completed_turns": completed, "errors": failures,
    }


def mcp_config(name: str, command: str, args: list[str], env: dict) -> list[str]:
    prefix = f"mcp_servers.{name}."
    settings = {
        "command": command,
        "args": args,
        "env": env,
        "startup_timeout_sec": 20,
        "tool_timeout_sec": 90,
    }
    flags = []
    for key, value in settings.items():
        if isinstance(value, dict):
            value = "{" + ",".join(f"{k}={json.dumps(v)}" for k, v in value.items()) + "}"
        else:
            value = json.dumps(value)
        flags.extend(["-c", prefix + key + "=" + value])
    return flags


def execute(arm, task, repetition, output, model, effort, timeout, github_mcp, gh):
    fixture, ground_truth = development_case(task)
    run_dir = output / f"dev-{task:02d}-{arm}-{repetition}"
    run_dir.mkdir(parents=True, exist_ok=False)
    working = run_dir / "work"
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
               "GH_ENTERPRISE_TOKEN": "replay-only-token",
               "GITHUB_ENTERPRISE_TOKEN": "replay-only-token",
               "GITHUB_PERSONAL_ACCESS_TOKEN": "replay-only-token",
               "GH_CONFIG_DIR": str(working / "gh-config")}
        args = [
            "codex", "exec", "--json", "--ephemeral", "--ignore-user-config",
            "--skip-git-repo-check", "--approve-for-me",
            "--cd", str(working), "-c", "model_reasoning_effort=" + json.dumps(effort),
        ]
        if model:
            args.extend(["--model", model])
        if arm == "B":
            args += mcp_config("tokenlab", sys.executable, ["-m", "tokenlab.server"], local_env)
        if arm == "A":
            args += mcp_config("github", github_mcp, ["stdio", "--toolsets", "actions", "--read-only"], {
                "GITHUB_PERSONAL_ACCESS_TOKEN": "replay-only-token",
                "GITHUB_HOST": mock.url,
            })
        instruction = INSTRUCTIONS[arm]
        if arm == "A1":
            instruction += (f" GitHub CLI path: {gh}. Use gh api with absolute URLs starting "
                            f"with {mock.url}/repos/. For job logs, use the absolute job logs endpoint.")
        if arm == "A2":
            instruction += f" Base URL: {mock.url}. Use replay-only-token if credentials are required."
        prompt = (
            f"Investigate up to five latest completed unsuccessful GitHub Actions runs in {fixture['repo']}. "
            "Identify the root cause of each failure and quote supporting evidence with run IDs. "
            "If evidence is unavailable, state that clearly. Only access the supplied fixture. "
            + instruction
        )
        args.append(prompt)
        code = None
        try:
            result = subprocess.run(args, cwd=working, env=env, text=True, encoding="utf-8",
                                    errors="replace", stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
            stdout, stderr, code = result.stdout, result.stderr, result.returncode
        except subprocess.TimeoutExpired as exc:
            stdout = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else exc.stdout or ""
            stderr = "execution timed out"
        except OSError as exc:
            stdout, stderr = "", str(exc)
        (run_dir / "trace.jsonl").write_text(stdout, encoding="utf-8")
        (run_dir / "stderr.txt").write_text(stderr, encoding="utf-8")
        summary = summarize_trace(stdout.splitlines())
        summary.update({
            "arm": arm, "task": task, "repetition": repetition,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "returncode": code, "requests": mock.requests,
            "fixture_sha256": hashlib.sha256(json.dumps(fixture, sort_keys=True).encode()).hexdigest(),
            "status": "completed" if code == 0 and summary["answer"] and mock.requests else "failed",
            "grading": None,
        })
        (run_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        (run_dir / "ground-truth.json").write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")
        return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=["A3", "B"])
    parser.add_argument("--tasks", nargs="+", type=int, default=[0])
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--model")
    parser.add_argument("--effort", default="low")
    parser.add_argument("--seed", type=int, default=20261218)
    parser.add_argument("--timeout", type=int, default=180)
    local_mcp = ROOT / ".benchmark-tools" / "github-mcp" / "github-mcp-server.exe"
    local_gh = ROOT / ".benchmark-tools" / "gh" / "bin" / "gh.exe"
    parser.add_argument("--github-mcp", default=shutil.which("github-mcp-server") or (
        str(local_mcp) if local_mcp.is_file() else None))
    parser.add_argument("--gh", default=shutil.which("gh") or (str(local_gh) if local_gh.is_file() else None))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--resume-output", type=Path,
                        help="Continue the exact saved schedule without rerunning attempted trials")
    parser.add_argument("--token-ceiling", type=int,
                        help="Stop between executions when observed total tokens reach this ceiling")
    args = parser.parse_args()
    if "A" in args.arms and not args.github_mcp:
        parser.error("arm A requires --github-mcp executable compatible with replay")
    if "A1" in args.arms and not args.gh:
        parser.error("arm A1 requires --gh executable compatible with replay")
    if not shutil.which("codex"):
        parser.error("codex CLI not found")
    if args.repetitions < 1 or any(not 0 <= task < 20 for task in args.tasks):
        parser.error("repetitions must be positive and development tasks are 0–19")
    if args.github_mcp:
        args.github_mcp = str(Path(args.github_mcp).resolve())
    if args.gh:
        args.gh = str(Path(args.gh).resolve())
    if args.token_ceiling is not None and args.token_ceiling <= 0:
        parser.error("token ceiling must be positive")
    if args.resume_output:
        output = args.resume_output.resolve()
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("implementation_sha256") != implementation_hash():
            parser.error("implementation changed since the schedule was frozen")
        schedule = manifest["schedule"]
        args.model = manifest["model"]
        args.effort = manifest["effort"]
        args.token_ceiling = manifest.get("token_ceiling")
    else:
        output = (args.output or ROOT / "benchmark" / "results" /
                  datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")).resolve()
        output.mkdir(parents=True, exist_ok=False)
        schedule = [(arm, task, rep) for task in args.tasks for arm in args.arms
                    for rep in range(args.repetitions)]
        random.Random(args.seed).shuffle(schedule)
        (output / "manifest.json").write_text(json.dumps({
            "schedule": schedule, "seed": args.seed, "model": args.model,
            "effort": args.effort, "development_only": True,
            "token_ceiling": args.token_ceiling,
            "implementation_sha256": implementation_hash(),
            "python": sys.version,
            "dependencies": {name: version(name) for name in ("mcp", "httpx", "tiktoken")},
            "codex_version": subprocess.run(["codex", "--version"], capture_output=True,
                                            text=True, timeout=15).stdout.strip(),
            "fixture_hashes": {
                str(task): hashlib.sha256(json.dumps(development_case(task)[0], sort_keys=True).encode()).hexdigest()
                for task in set(args.tasks)
            },
            "baseline_binaries": {
                name: hashlib.sha256(Path(path).read_bytes()).hexdigest()
                for name, path in {"github_mcp": args.github_mcp, "github_cli": args.gh}.items()
                if path
            },
        }, indent=2), encoding="utf-8")
    total = 0
    for path in output.glob("*/summary.json"):
        recorded = json.loads(path.read_text(encoding="utf-8"))
        total += recorded.get("total_tokens") or 0
    for arm, task, repetition in schedule:
        directory = output / f"dev-{task:02d}-{arm}-{repetition}"
        if (directory / "summary.json").exists():
            continue
        if directory.exists():
            print(f"Interrupted attempt preserved: {directory}")
            break
        if args.token_ceiling is not None and total >= args.token_ceiling:
            print(f"Token ceiling reached. Study incomplete after {total} observed tokens.")
            break
        summary = execute(arm, task, repetition, output, args.model, args.effort,
                          args.timeout, args.github_mcp, args.gh)
        total += summary["total_tokens"] or 0
        print(json.dumps({key: summary[key] for key in (
            "arm", "task", "repetition", "status", "total_tokens", "elapsed_seconds"
        )}), flush=True)
        if args.token_ceiling is not None and summary["total_tokens"] is None:
            print("Usage unavailable. Stopping the budgeted run with an incomplete study.")
            break
    print(f"Results: {output}")


if __name__ == "__main__":
    main()
