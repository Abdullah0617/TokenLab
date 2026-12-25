# Acceptance interpretation

The development pilot completed 120 executions. The frozen acceptance schedule
completed 525 executions across 35 synthetic tasks, five arms and three
repetitions. All executions reported host usage. The trace audit reported zero
flags. The results are in [RESULTS.md](RESULTS.md).

## Findings

The deterministic CLI (A3) used 45.5% fewer raw tokens than agent-generated
Python (A2), using the preregistered paired geometric mean. The one-sided 95%
lower bound was 39.1%. The mean score difference was +0.010, with a one-sided
95% lower bound of 0.000. These statistical endpoints passed.

The standalone MCP interface (B) used 27.3% more tokens than the same CLI
algorithm (A3). The paired 90% ratio interval was 1.187–1.359, entirely above
the 1.10 equivalence boundary. Both arms scored 2 on all 105 executions.
The evidence supports overhead in this setup and motivates investigating MCP
discovery and interface costs before building a general gateway.

Both A3 and B fetched follow-up evidence in 90 of 105 executions (85.7%),
exceeding the 20% operational threshold. Median wall time passed the 110%
threshold for both comparisons. One B execution recorded a workspace-routing
reconnection message; all executions completed. Per-arm subscription quota
could not be measured independently, so the cost/quota guardrail remains
unevaluated. Consequently the overall hypotheses are not established.

| Arm | Score-2 runs | Tokens per score-2 run | Tool calls |
| --- | ---: | ---: | ---: |
| A, GitHub MCP | 95 | 140,281 | 714 |
| A1, GitHub CLI | 102 | 116,008 | 538 |
| A2, agent Python | 104 | 98,000 | 394 |
| A3, TokenLab CLI | 105 | 57,249 | 557 |
| B, TokenLab MCP | 105 | 68,338 | 539 |

These counts use the original literal grader. The token metric includes
cached input once and output once. It does not measure subscription cost.
The proposal's illustrative 82.8% saving was hypothetical and has not been
validated by this experiment.

## Grading review

An arm-blinded sample of 52 answers was selected with seed 20261219 after
execution and manually reviewed against the frozen expected evidence by the
assistant. The first grader was the literal checker. Raw agreement was 52/52
(100%), with 51 score-2 answers and one score-1 answer. No sample disagreements
required adjudication. The review was independent of the checker, but was not
performed by a separate human or model and was not selected before results
were available. It does not fulfill a fully independent preselected-grader
design. The assistant also inspected all literal score-1 cases. One answer
contained the correct Rust diagnostic with an inserted zero-width character
and was a literal false negative. The frozen primary analysis retains its
original score. Other partial cases include missing diagnostics from truncated
MCP logs. The literal checker can also match a proof to the wrong run or miss
unsupported claims, so scores should be interpreted cautiously.

The review CSV and packet are stored in the local ignored
`benchmark/results/acceptance-review` directory. Raw trial artifacts and the
fixture corpus are also local ignored files. Preserve them securely for audit.

## Scope and next steps

The study uses synthetic replay data and one pinned host/model configuration.
The acceptance fixture identities were frozen after prototype development,
and the host did not provide physical isolation from grading files. See
[protocol amendments](PROTOCOL-AMENDMENTS.md). The audit found no flags in
recorded traces, which cannot establish complete isolation.

Prioritize improving the initial evidence selection and reducing follow-up
retrievals. Investigate MCP discovery and schema overhead using matched traces.
For a stronger claim, run a newly preregistered study with independently
selected and isolated tasks, an independent grader and observable cost
measurements. Evaluate a multi-server gateway only after testing multiple
distinct workflows against equivalent standalone implementations.
