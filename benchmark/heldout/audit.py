"""Inspect recorded execution traces for missing evidence and scope violations."""
import argparse
import json
from pathlib import Path
import re


def audit(results: Path):
    findings = []
    for summary in sorted(results.glob("*/summary.json")):
        data = json.loads(summary.read_text(encoding="utf-8"))
        trace = summary.parent / "trace.jsonl"
        issues = []
        if not data["requests"]:
            issues.append("no replay HTTP requests recorded")
        if data["total_tokens"] is None:
            issues.append("usage unavailable")
        for line in trace.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            item = event.get("item", {})
            if event.get("type") != "item.completed":
                continue
            if item.get("type") == "command_execution":
                command = item.get("command", "")
                urls = re.findall(r"https?://[^\s\\\"'<>]+", command)
                for url in urls:
                    if not re.match(r"https?://(?:127\.0\.0\.1|localhost)(?::\d+)?(?:/|$)", url):
                        issues.append("review command containing a non-replay URL")
                        break
            if item.get("type") == "web_search":
                issues.append("web search used")
        if issues:
            findings.append({"run": summary.parent.name, "issues": sorted(set(issues))})
    return findings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.results), indent=2))


if __name__ == "__main__":
    main()
