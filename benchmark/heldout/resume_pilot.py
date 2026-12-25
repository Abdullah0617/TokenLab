"""Resume a frozen development pilot in small subscription-monitored batches."""
import argparse
import json
from pathlib import Path

from benchmark.runner import execute, implementation_hash


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--max-runs", type=int, required=True)
    args = parser.parse_args()
    directory = args.directory.resolve()
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["implementation_sha256"] != implementation_hash():
        parser.error("implementation differs from frozen pilot")
    if args.max_runs < 1:
        parser.error("max-runs must be positive")
    from benchmark.runner import ROOT
    binaries = ROOT / ".benchmark-tools"
    count = 0
    for arm, task, repetition in manifest["schedule"]:
        path = directory / f"dev-{task:02d}-{arm}-{repetition}"
        if (path / "summary.json").is_file():
            continue
        if path.exists():
            parser.error(f"interrupted attempt needs preservation before retry: {path}")
        result = execute(arm, task, repetition, directory, manifest["model"], manifest["effort"], 150,
                         str(binaries / "github-mcp" / "github-mcp-server.exe"),
                         str(binaries / "gh" / "bin" / "gh.exe"))
        print(json.dumps({"arm": arm, "task": task, "repetition": repetition,
                          "tokens": result["total_tokens"], "status": result["status"]}), flush=True)
        count += 1
        if count >= args.max_runs or result["total_tokens"] is None:
            break


if __name__ == "__main__":
    main()
