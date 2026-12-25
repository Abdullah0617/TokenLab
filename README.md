# TokenLab

TokenLab executes predictable GitHub Actions investigation steps in Python and returns
compact evidence to an AI agent. The CLI and MCP server use exactly the same workflow.
The initial implementation is a local, read-only workflow engine.

## What TokenLab does

TokenLab focuses on GitHub Actions failure investigation. It filters logs locally,
groups repeated errors and lets Codex retrieve the original redacted lines.
It cannot push changes or rerun workflows.

**Example request** — Use TokenLab to investigate the latest failed GitHub
Actions run in owner/repository. Cite the run ID and log evidence, and flag
any missing details.

See the [live comparison](benchmark/LIVE-RESULTS.md) and
[benchmark limitations](benchmark/INTERPRETATION.md). Savings depend on the
task and evidence coverage.

## Setup

Requires Python 3.11 or later. From the project directory on Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m benchmark.demo
```

The demo creates a loopback GitHub replay server and uses synthetic CI logs, so no
GitHub credentials or AI model requests are necessary.

## Investigate real GitHub runs

Configure an explicit repository allowlist and a GitHub fine-grained token with
read-only Actions access. Set credentials through your normal environment or
secret manager, for example:

```powershell
$env:TOKENLAB_REPOS = "owner/repository"
$env:TOKENLAB_SESSION = [guid]::NewGuid().ToString()
# Set TOKENLAB_GITHUB_TOKEN in this environment using your secret manager.
.\.venv\Scripts\tokenlab.exe failed-workflows owner/repository --branch main --limit 5
.\.venv\Scripts\tokenlab.exe get-evidence REFERENCE --offset 0 --limit 30
```

The session ID must remain the same when retrieving evidence. Evidence is stored
locally for one hour by default. The workflow reports failed fetches, omitted
results, grouping signatures and references to original redacted log lines.
The default evidence budget is 2,000 estimated tokens. Run
`.\.venv\Scripts\python.exe -m tokenlab.token_budget` once to prepare the
optional offline o200k_base tokenizer cache. Without the cache, a conservative
ASCII-byte upper bound is used. The response records the sizing method.
Actual model input may differ due to framing and cached context.

Use a private evidence directory on shared systems. On POSIX the directory and
database are created with restrictive mode bits. On Windows they inherit the
parent directory's access control list. Redaction is best effort.

## MCP configuration

Launch the local STDIO server with:

```powershell
.\.venv\Scripts\tokenlab-mcp.exe
```

Replace the example paths and repository below. Set TOKENLAB_GITHUB_TOKEN in the environment that launches Codex.

```toml
[mcp_servers.tokenlab]
command = 'C:\Projects\TokenLab\.venv\Scripts\tokenlab-mcp.exe'
cwd = 'C:\Projects\TokenLab'
env_vars = ["TOKENLAB_GITHUB_TOKEN"]

[mcp_servers.tokenlab.env]
TOKENLAB_REPOS = "owner/repository"
TOKENLAB_EVIDENCE_DIR = 'C:\Projects\TokenLab\.tokenlab\evidence'
```

The MCP process maintains its own evidence session. Exposed tools:

| Tool | Purpose |
| --- | --- |
| `failed_workflows(repo, branch, limit)` | Summarize completed unsuccessful workflow runs |
| `get_evidence(ref, offset, limit)` | Retrieve original redacted lines for this session |

## Benchmark

The benchmark protocol is defined in [benchmark/protocol.md](benchmark/protocol.md).
The development harness creates a replay fixture and fresh Codex session for each
randomized run. It preserves the raw JSONL trace, output, elapsed time, endpoint
requests and host-reported token totals.

```powershell
.\.venv\Scripts\python.exe -m benchmark.runner --arms A3 B --tasks 0 1
```

For all five arms, provide official GitHub CLI and GitHub MCP server binaries:

```powershell
.\.venv\Scripts\python.exe -m benchmark.preflight --gh PATH_TO_GH --github-mcp PATH_TO_GITHUB_MCP
.\.venv\Scripts\python.exe -m benchmark.runner --arms A A1 A2 A3 B --tasks 0 1 --github-mcp PATH_TO_GITHUB_MCP --gh PATH_TO_GH
.\.venv\Scripts\python.exe -m benchmark.analysis benchmark/results/RUN_DIRECTORY --candidate B --baseline A3
```

External binaries are distributed separately. On Windows, binaries under `.benchmark-tools` are
automatically discovered if available. Versions installed for development:
GitHub CLI 2.108.0 and GitHub MCP Server 2.4.1.

The development runner uses Codex automatic approval review and can consume
subscription quota. The independent held-out acceptance experiment requires the
dataset freeze, grading, sample size, and spending or quota ceiling described in
the protocol. Development results do not establish an acceptance claim.

### Pilot and held-out validation

The full development pilot is eight tasks, all five arms and three repetitions.
After the pilot, create a blind scoring packet, record grades using the rubric,
and calculate the planned independent sample size:

```powershell
.\.venv\Scripts\python.exe -m benchmark.grading.manage export benchmark/results/development-pilot benchmark/results/pilot-grading
.\.venv\Scripts\python.exe -m benchmark.grading.manage apply benchmark/results/development-pilot benchmark/results/pilot-grading benchmark/results/pilot-grading/scores.csv
.\.venv\Scripts\python.exe -m benchmark.heldout.planning benchmark/results/development-pilot benchmark/results/acceptance-plan.json
```

Generate a new synthetic pool with `python -m benchmark.heldout.generate benchmark/heldout-data`. Historical fixtures and private execution traces are excluded from this distribution.
The acceptance runner freezes the selected sample, randomized schedule, binary
hashes, model settings and budget. It can execute a bounded batch and resume
exactly the same schedule. A token ceiling is an observed raw-token stopping
boundary between executions, and a single execution can cross it.

```powershell
.\.venv\Scripts\python.exe -m benchmark.heldout.run benchmark/heldout-data benchmark/results/acceptance-plan.json benchmark/results/acceptance --model PINNED_MODEL --gh PATH_TO_GH --github-mcp PATH_TO_GITHUB_MCP --token-ceiling APPROVED_RAW_TOKEN_LIMIT --budget-description "Approved budget" --max-runs 10
```

Use the same arguments with `--resume` to continue a frozen schedule. After
independent grading, run `python -m benchmark.heldout.acceptance
benchmark/results/acceptance` to assess the preregistered statistical endpoints.
For subscription-only operation, replace `--token-ceiling APPROVED_RAW_TOKEN_LIMIT`
with `--subscription-ceiling 90` and keep the bounded `--max-runs` setting.
The observer must check the shared account quota before starting each batch.
For the development smoke measurements, see
[benchmark/SMOKE-RESULTS.md](benchmark/SMOKE-RESULTS.md). The recorded deviations
and experimental limitations are in [benchmark/PROTOCOL-AMENDMENTS.md](benchmark/PROTOCOL-AMENDMENTS.md).
The completed acceptance results and their interpretation are in
[benchmark/RESULTS.md](benchmark/RESULTS.md) and
[benchmark/INTERPRETATION.md](benchmark/INTERPRETATION.md).

## Current scope

The implemented workflow handles read-only CI diagnosis. The replay adapter,
CLI, MCP server and analysis harness support development testing. The general
multi-server gateway is the proposed next milestone after validating the
workflow engine empirically.
