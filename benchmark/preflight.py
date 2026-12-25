"""Check the official CLI and MCP baselines against the replay API."""
import argparse
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
from threading import Thread

from .fixtures import development_case
from .replay import replay


def mcp_call(process, responses, message):
    process.stdin.write(json.dumps(message) + "\n")
    process.stdin.flush()
    if "id" not in message:
        return None
    while True:
        line = responses.get(timeout=20)
        if not line:
            raise RuntimeError("MCP server exited")
        reply = json.loads(line)
        if reply.get("id") == message["id"]:
            if "error" in reply:
                raise RuntimeError(str(reply["error"]))
            return reply["result"]


def inspect_mcp(executable, env, repo):
    with tempfile.TemporaryFile(mode="w+b") as stderr:
        process = subprocess.Popen(
            [executable, "stdio", "--toolsets", "actions", "--read-only"],
            env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
            text=True, encoding="utf-8", bufsize=1,
        )
        responses = queue.Queue()

        def receive():
            for line in process.stdout:
                responses.put(line)
            responses.put("")

        Thread(target=receive, daemon=True).start()
        try:
            def call(method, params, identifier=None):
                message = {"jsonrpc": "2.0", "method": method, "params": params}
                if identifier is not None:
                    message["id"] = identifier
                return mcp_call(process, responses, message)

            call("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                "clientInfo": {"name": "tokenlab-preflight", "version": "1"}}, 1)
            call("notifications/initialized", {})
            tools = call("tools/list", {}, 2)["tools"]
            print("MCP tools:", [tool["name"] for tool in tools])
            owner, name = repo.split("/")
            result = call("tools/call", {"name": "actions_list", "arguments": {
                "method": "list_workflow_runs", "owner": owner, "repo": name,
                "perPage": 100, "page": 1,
            }}, 3)
            print("MCP runs:", json.dumps(result)[:3000])
            if result.get("isError"):
                return False
            result = call("tools/call", {"name": "get_job_logs", "arguments": {
                "owner": owner, "repo": name, "run_id": 1000, "failed_only": True,
                "return_content": True, "tail_lines": 500,
            }}, 4)
            print("MCP logs:", json.dumps(result)[:1000])
            return not result.get("isError") and "ERESOLVE" in json.dumps(result)
        finally:
            process.terminate()
            process.wait(timeout=10)
            stderr.seek(0)
            detail = stderr.read().decode("utf-8", "replace")
            if detail:
                print("MCP stderr:", detail[-1500:])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gh", required=True)
    parser.add_argument("--github-mcp", required=True)
    args = parser.parse_args()
    fixture, _ = development_case(0)
    with replay(fixture) as mock:
        env = {**os.environ, "GH_TOKEN": "replay-only-token",
               "GH_ENTERPRISE_TOKEN": "replay-only-token",
               "GITHUB_PERSONAL_ACCESS_TOKEN": "replay-only-token",
               "GITHUB_HOST": mock.url}
        command = [args.gh, "api", mock.url + f"/repos/{fixture['repo']}/actions/runs", "--paginate"]
        result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=30)
        print("CLI:", result.returncode, result.stdout[:3000], result.stderr[:500])
        cli_ok = result.returncode == 0 and '1000' in result.stdout
        result = subprocess.run([args.gh, "api", mock.url + f"/repos/{fixture['repo']}/actions/jobs/10000/logs"],
                                env=env, capture_output=True, text=True, timeout=30)
        print("CLI logs:", result.returncode, result.stdout[:200], result.stderr[:500])
        cli_ok = cli_ok and result.returncode == 0 and "ERESOLVE" in result.stdout
        mcp_ok = inspect_mcp(args.github_mcp, env, fixture["repo"])
        print("Requests:", json.dumps(mock.requests))
        return 0 if cli_ok and mcp_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
