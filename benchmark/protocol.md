# TokenLab benchmark protocol

Date drafted: 2026-12-18. Status: proposed pre-registration. No implementation or trial results yet.

## 1. Purpose

Evaluate whether deterministic CI diagnosis reduces total model tokens while preserving accuracy, and isolate the incremental effect of exposing the same implementation through MCP. Defer the general gateway until multi-workflow evidence supports its value.

## 2. Arms

| Arm | Interface and execution |
| --- | --- |
| A | Conventional GitHub MCP tools |
| A1 | Native GitHub CLI and shell filtering with grep equivalents and tail |
| A2 | Agent-generated Python scripts |
| A3 | Pre-written deterministic CLI workflow, available through a brief documented instruction or skill |
| B | Standalone MCP workflow using exactly the same algorithm as A3 |

A3 and B share the fetcher, parser, grouping logic, evidence budget, redaction, output representation, and fixtures. Count all interface discovery and instruction overhead. Give every arm the same model, reasoning settings, task wording, underlying data, access permissions, time allowance and required output. Provide equivalent capability descriptions without revealing ground truth. Arm-specific instructions may specify the permitted interface. Record any unavoidable host configuration differences.

## 3. Data and replay

Use 20 tuning tasks plus a target of at least 35 independently held-out tasks. Freeze held-out task identities and ground truth before algorithm development. Restrict tuning and the pilot to the development set. Choose the final held-out sample size from the pilot's paired variance and power analysis before accessing held-out results. Increase the set if necessary using the predeclared sampling method.

Cover early, middle and late root causes, installation, lint, compilation, tests, timeout, startup failure, flaky tests, cascades, ambiguous shared error strings, large logs, empty results and partial failures. Include original proof lines and source identifiers in a separate grading dataset unavailable to the agents. Prefer novel synthetic or appropriately authorized private fixtures.

All arms use the same local replay API. Test the pinned GitHub MCP implementation, CLI and Python clients against the mock before implementing the workflow. Verify base URL configuration, TLS requirements, pagination headers, rate-limit responses, error semantics, redirects to ZIP logs and attempt-specific log downloads. Restrict network traffic to the mock in benchmark runs. Keep unit-test fixture adapters separate from measured runtime paths. For realistic fidelity, validate mock behavior against authorized upstream examples before freezing fixtures.

## 4. Workflow contract

- Retrieve completed unsuccessful runs, including failure, timed_out and startup_failure where supported. Respect pagination and distinguish run attempts. Skip in-progress runs. Cache only eligible immutable results by repository, run ID and attempt within the individual run.
- Use job and failed-step metadata before ranking annotation lines, exceptions, exit failures and contextual warnings. Preserve earliest relevant evidence, terminal failure context and distinct underlying errors. Normalize only grouping signatures. Retain original lines and metadata.
- Bound concurrency, retries, archive entry count, decompressed bytes, extraction time, groups and evidence size. Start with a 2,000-token evidence budget including metadata. Tune on development tasks, then freeze. Report missing runs, omitted groups and truncation explicitly. Never imply that similar errors prove a common cause.
- Use a repository allowlist and read-only credentials scoped to Actions access for real GitHub use. Use disposable credentials for the mock. Redact secrets on storage and retrieval on a best-effort basis. Treat evidence as untrusted data and enforce policy independently of its content. Use session-scoped opaque references, restrictive local storage permissions and an explicit evidence TTL.
- `failed_workflows(repo, branch, limit)` limits the number of eligible completed runs. Results include run IDs, attempt, failed-step metadata, exit code when available, evidence references, completion status and omission counts.
- `get_evidence(ref, offset, limit)` uses zero-based line offsets and line counts, with a hard maximum of 100 lines per call and a response byte cap. Returns truncation status and next offset. Preserve retrieval authorization and lifetime checks.

## 5. Pilot and freeze

Run eight tuning tasks, five arms and three repetitions, for 120 executions. Use the pilot to verify the harness, establish variance, estimate quota/cost, test grading and determine the full sample size. Pilot observations cannot establish acceptance.

Before the held-out run, freeze the strongest conventional baseline among A, A1 and A2 using the tuning data. Select the lowest geometric mean of per-task average token totals among candidates whose mean accuracy is within 0.3 points of the highest-scoring conventional candidate on tuning data. Break ties by diagnosis score, then arm ID. Freeze the primary deterministic arm (A3 or B) using the same rule within that pair. Report B versus the selected conventional baseline as a pre-specified secondary comparison if A3 is selected. This prevents selecting winners on held-out outcomes.

Commit the frozen protocol, task manifest hashes, model and tool versions, prompts, selected arms, algorithm configuration, analysis version, sample size, RNG seed and budget before testing. If repository setup is pending, preserve this draft until it can be committed. Record every later amendment with date and reason. Re-freeze before a new independent acceptance run if substantive changes are required.

## 6. Execution and accounting

Randomize the order of tasks, arms and repetitions with the recorded seed. Run each in a fresh host session, isolated directory and fresh application cache. Prevent persistence of generated scripts across A2 runs. Record provider-managed cache behavior since it may be outside experimental control. Never discard failures or inconvenient results.

Collect complete host-reported input, cached-input and output usage across every model request, including discovery, schemas when transmitted, retries, tool calls and evidence retrieval. Count cached input once as a subset of input. Where reasoning tokens are reported within output, record them separately without adding them again. If usage is unavailable, flag the run as unmeasurable and report it as such. Do not claim complete aggregate savings from incomplete accounting. Record tool schema and response estimates separately for diagnosis, with explicit tokenizer and representation.

Raw input plus output is the headline metric. For API billing, freeze the provider/model pricing table, currency, date, cache-read and cache-write treatment and reasoning billing before testing. Compute estimated cost from the applicable categories without double counting. For subscription testing, identify the subscription and record observable quota consumption where supported. Do not equate estimated API cost with subscription billing. If meaningful quota or cost comparisons cannot be measured, report that guardrail as unevaluated and make the limitations of any pass claim explicit.

## 7. Rubric and analysis

Blind graders evaluate the answer against frozen root causes and proof lines. Score 2 for correct diagnosis supported by evidence, 1 for partial diagnosis or missing evidence, 0 for incorrect, unsupported or failed completion. Use a second independent grader on a preselected sample, report raw agreement and adjudicate disagreements using the rubric.

The independent unit is a task. Average repetitions within task and arm. Calculate paired differences and ratios using matching tasks. Bootstrap whole tasks, retaining all paired arms and repetitions within each resampled task. Use a fixed seed and 10,000 resamples. Pre-register a final sample size and one-sided 95% lower confidence bounds for accuracy and savings. For equivalence, use two one-sided 5% tests, equivalently a two-sided 90% interval under the same bootstrap method. Pilot variance should inform the sample size for both accuracy and token endpoints. Report sensitivity to failed runs and missing usage without dropping them from correctness counts.

Compute per-task token ratios using arithmetic means across repetitions. Aggregate ratios using their geometric mean. Savings equal one minus the ratio. Also report total observed tokens, count of score-2 diagnoses and tokens per correct diagnosis, undefined if the count is zero. Report the share of runs with at least one follow-up evidence fetch, tool failures, recipe selection rate, and median wall time with upstream/processing/interface timing when available.

## 8. Hypotheses and decisions

| Hypothesis | Pass conditions on held-out tasks |
| --- | --- |
| H1 algorithm | Frozen deterministic arm versus frozen conventional baseline. One-sided 95% lower confidence bound on raw token savings at least 20%. One-sided 95% lower bound of the mean score difference above -0.3 on the 0–2 scale. |
| H2 packaging | B versus A3. Entire two-sided 90% CI for the geometric mean token ratio within 0.90–1.10. One-sided 95% lower bound of score difference above -0.3. |

Both hypotheses also require estimated API cost or observable quota use to be no worse than the corresponding baseline, when measurable. Pre-register the observed metric and test direction. Report retrieval frequency below 20% and median wall time no more than 110% of the comparator as operational guardrails. Report other arms descriptively. Do not present a failed equivalence test as proof of a difference. Distinguish demonstrated savings, demonstrated overhead, and inconclusive results.

If H1 passes and H2 establishes comparable usage, the measured advantage belongs to the deterministic algorithm. Evaluate MCP discoverability, safety, shared storage and integration effort separately. If B demonstrates a token overhead exceeding 10%, investigate packaging. If H1 fails, reconsider the algorithm or task selection on a new development set. Accuracy, cost or quota guardrail failures must be disclosed even when raw tokens fall.

## 9. Spending and stopping

At 35 held-out tasks, five arms and three repetitions, the full acceptance experiment requires 525 executions. The actual count may grow with the power estimate. The illustrative 25,000 tokens per execution would imply 13,125,000 tokens before any pilot, development or retries. After the pilot, estimate cost and quota from actual observed usage. Set and record a user-approved full-run quota or spending ceiling before executing the held-out experiment. Do not selectively stop based on favorable results. If the limit prevents completion, report the study as incomplete.

## 10. Future gateway

Only after validating the workflow engine, investigate multi-server integration across at least two or three distinct workflows. Compare the gateway and standalone tools with identical processing and equivalent exposure. Measure aggregate tokens, correctness, maintenance effort, discovery overhead and shared infrastructure benefits. The gateway should earn its complexity through evidence. Model reviews of this plan are feasibility opinions. Publish empirical performance claims only after measured experiments.
