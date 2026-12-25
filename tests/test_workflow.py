from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from benchmark.fixtures import development_case
from benchmark.replay import replay
from tokenlab.config import Config
from tokenlab.service import Service
from tokenlab.workflow import size_bound


def config(server, tmp_path, fixture):
    return Config(server.url, "fixture-token", frozenset({fixture["repo"]}), tmp_path)


@pytest.mark.parametrize("index", [0, 1, 2, 3, 7])
def test_failure_evidence(index, tmp_path):
    fixture, grade = development_case(index)
    with replay(fixture) as mock:
        service = Service("test", config(mock, tmp_path, fixture))
        result = json.loads(service.failed_workflows(fixture["repo"]))
        assert result["complete"]
        assert result["eligible_runs"] == 1
        assert result["runs"][0]["run"] == grade["run_id"]
        assert result["groups"]
        assert grade["root_cause"] in json.dumps(result)
        assert result["runs"][0]["attempt"] == fixture["runs"][1]["metadata"]["run_attempt"]
        assert size_bound(result) <= 2000
        group = next(group for group in result["groups"] if grade["root_cause"] in group["text"])
        reference = group["evidence"][0]
        page = json.loads(service.get_evidence(reference["ref"], reference["offset"], 1))
        assert grade["root_cause"] in page["lines"][0]["text"]
        assert not any("Authorization" in str(request) for request in mock.requests)
        with pytest.raises(PermissionError):
            Service("different-session", config(mock, tmp_path, fixture)).get_evidence(reference["ref"])


def test_partial_failure_and_allowlist(tmp_path):
    fixture, _ = development_case(1)
    fixture["runs"][1]["logs_error"] = 404
    with replay(fixture) as mock:
        service = Service("test", config(mock, tmp_path, fixture))
        result = json.loads(service.failed_workflows(fixture["repo"]))
        assert not result["complete"]
        assert result["missing_runs"] == 1
        assert result["runs"][0]["errors"]
        with pytest.raises(PermissionError):
            service.failed_workflows("other/repo")
        with pytest.raises(ValueError):
            service.failed_workflows(fixture["repo"], limit=100)


def test_empty_results(tmp_path):
    fixture, _ = development_case(1)
    fixture["runs"] = fixture["runs"][:1]
    with replay(fixture) as mock:
        result = json.loads(Service("test", config(mock, tmp_path, fixture)).failed_workflows(fixture["repo"]))
        assert result["complete"] and result["eligible_runs"] == 0


def test_multiple_runs_and_rate_limit(tmp_path):
    fixture, grade = development_case(8)
    fixture["transient"] = {f"/repos/{fixture['repo']}/actions/runs": [429]}
    with replay(fixture) as mock:
        service = Service("test", config(mock, tmp_path, fixture))
        result = json.loads(service.failed_workflows(fixture["repo"]))
        assert result["complete"]
        assert result["eligible_runs"] == 2
        assert all(expected["proof"] in json.dumps(result) for expected in grade["expected"])
        assert sum(request["path"].endswith("/actions/runs") for request in mock.requests) >= 2


def test_archive_limits(tmp_path):
    fixture, _ = development_case(19)
    with replay(fixture) as mock:
        cfg = replace(config(mock, tmp_path, fixture), max_expanded_bytes=64)
        result = json.loads(Service("test", cfg).failed_workflows(fixture["repo"]))
        assert not result["complete"]
        assert result["missing_runs"] == 1
        assert "archive expansion limit" in json.dumps(result)


def test_redaction_and_expiration(tmp_path):
    fixture, _ = development_case(1)
    fixture["runs"][1]["files"] = {"build.txt": "error password=not-for-output fixture-token"}
    with replay(fixture) as mock:
        cfg = config(mock, tmp_path, fixture)
        service = Service("test", cfg)
        result = json.loads(service.failed_workflows(fixture["repo"]))
        ref = result["runs"][0]["ref"]
        assert "not-for-output" not in service.get_evidence(ref)
        assert "fixture-token" not in service.get_evidence(ref)
        expired = Service("expired", replace(cfg, evidence_ttl=0))
        ref = json.loads(expired.failed_workflows(fixture["repo"]))["runs"][0]["ref"]
        with pytest.raises(PermissionError):
            expired.get_evidence(ref)


def test_cli_and_mcp_stdio(tmp_path):
    fixture, grade = development_case(2)
    with replay(fixture) as mock:
        env = {**os.environ, "TOKENLAB_API_URL": mock.url, "TOKENLAB_REPOS": fixture["repo"],
               "TOKENLAB_EVIDENCE_DIR": str(tmp_path), "TOKENLAB_SESSION": "test",
               "TOKENLAB_GITHUB_TOKEN": "fixture-token"}
        cli = subprocess.run([sys.executable, "-m", "tokenlab.cli", "failed-workflows", fixture["repo"]],
                             env=env, capture_output=True, text=True, timeout=30, check=True)
        assert grade["root_cause"] in cli.stdout
        # Exercise the actual stdio protocol with the official SDK server.
        launch = [sys.executable, "-m", "tokenlab.server"]
        commands = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                        "clientInfo": {"name": "test", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "failed_workflows", "arguments": {"repo": fixture["repo"]}}},
        ]
        process = subprocess.Popen(launch, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, encoding="utf-8", bufsize=1)
        try:
            for command in commands:
                process.stdin.write(json.dumps(command) + "\n")
                process.stdin.flush()
                if "id" in command:
                    line = process.stdout.readline()
                    assert line, process.stderr.read()
                    response = json.loads(line)
                    assert response["id"] == command["id"]
                    assert "error" not in response, response
                    if command["id"] == 2:
                        assert {tool["name"] for tool in response["result"]["tools"]} == {
                            "failed_workflows", "get_evidence"}
                    if command["id"] == 3:
                        assert grade["root_cause"] in json.dumps(response)
        finally:
            process.terminate()
            process.wait(timeout=10)

