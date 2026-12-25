"""Extract failure evidence without using a language model."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import io
import re
import time
import zipfile

from .config import Config
from .evidence import EvidenceStore, redact
from .github import GitHub, GitHubError
from .token_budget import size as size_bound, method as budget_method


FAILURES = {"failure", "timed_out", "startup_failure"}
SIGNAL = re.compile(
    r"(?i)##\[error\]|\b(?:err!?|error|\w+error|exception|\w+exception|traceback|fatal|"
    r"failed|failure|timeout|timed out|cannot|could not|not found|refused|denied|assertion)\b|exit code\s+[1-9]"
)
TERMINAL = re.compile(r"(?i)process completed with exit code|exit status|job failed|step failed")
WARNING = re.compile(r"(?i)##\[warning\]|\bwarning\b")
TIMESTAMP = re.compile(r"^\d{4}-\d\d-\d\dT\S+\s+")
NUMBER = re.compile(r"\b\d+\b")


def signature(text: str) -> str:
    normalized = TIMESTAMP.sub("", text).strip().lower()
    normalized = re.sub(r"\b[0-9a-f]{12,}\b", "<id>", normalized)
    return NUMBER.sub("<n>", normalized)[:350]


def decode_archive(archive: bytes, config: Config) -> list[dict]:
    lines = []
    expanded = 0
    deadline = time.monotonic() + config.timeout
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as logs:
            entries = logs.infolist()
            if len(entries) > config.max_entries:
                raise GitHubError("archive contains too many entries")
            for entry in entries:
                if entry.is_dir():
                    continue
                if expanded + entry.file_size > config.max_expanded_bytes:
                    raise GitHubError("archive expansion limit exceeded")
                with logs.open(entry) as stream:
                    data = bytearray()
                    while chunk := stream.read(65536):
                        if time.monotonic() > deadline:
                            raise GitHubError("archive extraction timed out")
                        expanded += len(chunk)
                        if expanded > config.max_expanded_bytes:
                            raise GitHubError("archive expansion limit exceeded")
                        data.extend(chunk)
                decoded = data.decode("utf-8", errors="replace")
                for index, line in enumerate(io.StringIO(decoded), 1):
                    if len(lines) >= config.max_log_lines:
                        raise GitHubError("log line limit exceeded")
                    if index % 1024 == 0 and time.monotonic() > deadline:
                        raise GitHubError("archive extraction timed out")
                    line = line.rstrip("\r\n")
                    lines.append({"file": entry.filename, "line": index, "text": redact(line, config.token)})
    except GitHubError:
        raise
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise GitHubError("invalid or unsupported archive") from exc
    return lines


def rank_lines(lines: list[dict], failed_steps: list[dict]) -> list[dict]:
    candidates = []
    seen = set()
    for offset, line in enumerate(lines):
        raw = TIMESTAMP.sub("", line["text"])
        if SIGNAL.search(raw) or WARNING.search(raw):
            key = signature(raw)
            if key in seen:
                continue
            seen.add(key)
            rank = 2 if SIGNAL.search(raw) else 5
            if "##[error]" in raw.lower() or "traceback" in raw.lower():
                rank = 0
            if TERMINAL.search(raw):
                rank = 4
            file = line["file"].lower()
            in_failed_step = any(
                step["step"].lower().replace(" ", "_") in file.replace(" ", "_")
                for step in failed_steps if step["step"]
            )
            candidates.append((rank, not in_failed_step, offset, line, key))
    # Reserve space for the earliest relevant error and last terminal failure.
    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    errors = [item for item in candidates if item[0] < 4]
    terminals = [item for item in candidates if item[0] == 4]
    priority = []
    if errors:
        priority.append(min(errors, key=lambda item: item[2]))
    if terminals:
        priority.append(max(terminals, key=lambda item: item[2]))
    candidates = priority + [item for item in candidates if item not in priority]
    return [
        {"offset": offset, "file": line["file"], "line": line["line"],
         "text": TIMESTAMP.sub("", line["text"])[:450], "signature": key}
        for _, _, offset, line, key in candidates
    ]


@dataclass
class Workflow:
    config: Config
    store: EvidenceStore

    def failed_workflows(self, repo: str, branch: str | None = None, limit: int = 5) -> dict:
        self.config.authorize(repo)
        if not 1 <= limit <= 20:
            raise ValueError("limit must be 1–20")
        github = GitHub(self.config)
        started = time.monotonic()
        runs = []
        issues = []
        try:
            try:
                seen = set()
                for run in github.runs(repo, branch):
                    key = (int(run["id"]), int(run.get("run_attempt", 1)))
                    if run.get("status") != "completed" or run.get("conclusion") not in FAILURES:
                        continue
                    if key in seen:
                        continue
                    seen.add(key)
                    runs.append(run)
                    if len(runs) == limit:
                        break
            except GitHubError as exc:
                issues.append(str(exc))
            with ThreadPoolExecutor(max_workers=self.config.concurrency) as pool:
                results = list(pool.map(lambda run: self._inspect(github, repo, run), runs))
        finally:
            github.close()
        groups = {}
        summaries = []
        for item in results:
            for candidate in item.pop("candidates"):
                key = candidate.pop("signature")
                group = groups.setdefault(key, {"text": candidate["text"], "evidence": []})
                group["evidence"].append({
                    "run": item["run"], "attempt": item["attempt"],
                    "file": candidate["file"], "line": candidate["line"],
                    "ref": item["ref"], "offset": candidate["offset"],
                })
            summaries.append(item)
        result = {
            "repo": repo, "eligible_runs": len(runs), "runs": [], "groups": [],
            "omitted_runs": len(summaries), "omitted_groups": len(groups),
            "missing_runs": sum(bool(item["errors"]) for item in summaries),
            "complete": not issues and all(not item["errors"] for item in summaries),
            "issues": issues, "elapsed_ms": round((time.monotonic() - started) * 1000),
            "budget_method": budget_method(),
        }
        for item in summaries:
            result["runs"].append(item)
            result["omitted_runs"] -= 1
            if size_bound(result) > self.config.evidence_budget:
                result["runs"].pop()
                result["omitted_runs"] += 1
        for group in groups.values():
            if len(group["evidence"]) > 5:
                group["omitted_evidence"] = len(group["evidence"]) - 5
            group["evidence"] = group["evidence"][:5]
            result["groups"].append(group)
            result["omitted_groups"] -= 1
            if size_bound(result) > self.config.evidence_budget:
                result["groups"].pop()
                result["omitted_groups"] += 1
        return result

    def _inspect(self, github: GitHub, repo: str, run: dict) -> dict:
        run_id = int(run["id"])
        attempt = int(run.get("run_attempt", 1))
        item = {
            "run": run_id, "attempt": attempt, "conclusion": run["conclusion"],
            "url": run.get("html_url", f"https://github.com/{repo}/actions/runs/{run_id}"),
            "failed_steps": [], "ref": None, "errors": [], "candidates": [],
            "exit_code": None,
        }
        try:
            jobs = github.jobs(repo, run_id, attempt)
            for job in jobs:
                for step in job.get("steps", []):
                    if step.get("conclusion") in FAILURES:
                        item["failed_steps"].append({
                            "job": redact(str(job.get("name", "")), self.config.token)[:120],
                            "step": redact(str(step.get("name", "")), self.config.token)[:120],
                            "number": step.get("number"),
                        })
            if len(item["failed_steps"]) > 3:
                item["omitted_steps"] = len(item["failed_steps"]) - 3
                item["failed_steps"] = item["failed_steps"][:3]
        except GitHubError as exc:
            item["errors"].append(str(exc))
        try:
            lines = decode_archive(github.logs(repo, run_id, attempt), self.config)
            item["ref"] = self.store.put(repo, lines)
            candidates = rank_lines(lines, item["failed_steps"])
            item["candidates"] = candidates[:40]
            if len(candidates) > 40:
                item["omitted_candidates"] = len(candidates) - 40
            for line in reversed(lines):
                match = re.search(r"(?i)exit (?:code|status)\s+(\d+)", line["text"])
                if match:
                    item["exit_code"] = int(match.group(1))
                    break
        except GitHubError as exc:
            item["errors"].append(str(exc))
        return item

