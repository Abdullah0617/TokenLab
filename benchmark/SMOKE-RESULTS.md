# Development smoke trials

These results establish that the local benchmark plumbing works with real Codex
sessions. They are development observations and do not satisfy the acceptance protocol.

## Matched five-arm smoke trial

The run directory `benchmark/results/20261218-115333` contains one execution per
arm on development fixture 1 (an unused TypeScript variable). Every answer identified
run 1001 and quoted the relevant original log line.

| Arm | Raw input + output tokens | Wall time (s) | Replay API requests |
| --- | ---: | ---: | ---: |
| A (official GitHub MCP) | 77,326 | 20.385 | 7 |
| A1 (official GitHub CLI) | 67,783 | 33.995 | 7 |
| A2 (agent-generated Python) | 55,402 | 32.791 | 12 |
| A3 (prewritten TokenLab CLI) | 40,206 | 24.408 | 4 |
| B (TokenLab MCP) | 53,677 | 23.736 | 4 |

All values come from the respective `summary.json` files and raw host JSONL
traces. Cached input is included exactly once in the headline token totals.
One execution per arm provides no estimate of task-level uncertainty. This
smoke trial used the host-selected default model, before the model and tokenizer
settings were pinned for the development pilot.

## Additional checks

- The two-arm smoke run on fixture 0 in `20261218-115132` produced correct,
  evidenced diagnoses through both TokenLab interfaces. A3 observed 55,582 raw
  tokens, B observed 53,736 raw tokens.
- The pinned-model MCP smoke run on fixture 8 in `20261218-115743` correctly
  diagnosed two independent unsuccessful workflow runs with 61,251 raw tokens.
- Earlier runs in `20261218-114912`, `20261218-114936`, and `20261218-115041`
  preserve startup and tool-approval errors. The development runner was adjusted
  to use the supported noninteractive automatic-review mode.

No token-saving, cost, or equivalence acceptance hypothesis is claimed from
these smoke results.
