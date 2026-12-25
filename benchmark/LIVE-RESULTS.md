# Live GitHub comparison

Date 2026-12-19. Three public repositories were queried using real GitHub
Actions and the Codex subscription. Each pair used the same model
(`gpt-6.2-sol`, low effort), with GitHub MCP first and TokenLab MCP second.
The task requested the latest completed run with conclusion failure, timed_out
or startup_failure, its immediate cause, original evidence and missing evidence.
The first pair used the broader wording "unsuccessful"; both selected the
same failed run. Later pairs used the explicit conclusions.

| Repository | GitHub MCP | TokenLab MCP | Raw tokens saved |
| --- | ---: | ---: | ---: |
| cli/cli | 216,527 | 124,352 | 42.57% |
| actions/checkout | 131,495 | 43,965 | 66.57% |
| microsoft/TypeScript | 168,046 | 72,937 | 56.60% |
| Total | 516,068 | 241,254 | 53.25% |

Raw tokens are Codex-reported input plus output. Cached input is included once
within input. These totals do not measure money or subscription quota savings.
The earlier checkout attempt selected an action_required run and was excluded
after narrowing the task to actual failure conclusions.

## Evidence and limitations

- [cli/cli run 50430577146](https://github.com/cli/cli/actions/runs/50430577146):
  both methods identified the checksum download timeout and subsequent missing
  executable. TokenLab used 15 follow-up evidence calls.
- [actions/checkout run 47545319181](https://github.com/actions/checkout/actions/runs/47545319181):
  both reported the failure and unavailable diagnostic logs. No cause could
  be established. The cheaper result cannot demonstrate successful diagnosis.
- [TypeScript run 50224613975](https://github.com/microsoft/TypeScript/actions/runs/50224613975):
  both identified failing compiler regression tests. TokenLab reported omitted
  evidence groups and failed steps and did not inspect the concurrent job.
  GitHub MCP also discussed a different run that finished later. Coverage differed.

The comparison is exploratory, with one pair per repository and fixed order.
Live data, caching, tool behavior and answer coverage can affect the result.
The aggregate is an observed token reduction for these executions, with no
established general accuracy or cost guarantee. A stronger test would pin run
IDs and require evidence for every failed job, repeat in alternating order,
and grade the answers independently.

Per-arm summaries, usage and MCP call names are in the local ignored
`benchmark/results/live-cli`, `live-checkout-failure` and
`live-typescript` directories. The tool uses read-only MCP configurations.
Shared quota was checked before each invocation and remained below 90%.
