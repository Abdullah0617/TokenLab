# TokenLab proposal for independent technical review

## Goal

Build a local MCP gateway that reduces total AI-agent token usage by executing predictable tool sequences in ordinary Python, exposing compact tool definitions, and returning concise evidence. Evaluate whether the same tasks complete correctly with fewer total tokens and reasonable latency.

## Proposed architecture

```text
Codex / Claude Code / other MCP host
                 |
          TokenLab MCP server
                 |
       Tool registry and router
                 |
       Python workflow executor
                 |
    Existing GitHub / filesystem / other MCP servers
```

TokenLab acts as an MCP server to the host and an MCP client to configured upstream servers. It discovers tools through `tools/list`, records their schemas and routes calls using `tools/call`. Tool names and capabilities differ by upstream server.

## Example workflow

The user asks Codex to check failed GitHub Actions runs, identify likely root causes and suggest fixes.

| Step | Without TokenLab | With TokenLab |
| --- | --- | --- |
| 1 | Codex requests workflow runs | Codex calls a supported `failed_workflows` recipe with the repository |
| 2 | Codex reads runs and selects failures | Python filters runs and handles pagination |
| 3 | Codex requests logs for failed runs | Python fetches logs with bounded concurrency |
| 4 | Codex reads logs and groups errors | Python groups repeated errors and retains run IDs and evidence |
| 5 | Codex explains likely causes | Codex reads the summary and explains likely causes |

Example proposed tool call

```json
{"repo":"owner/my-project"}
```

Example response

```json
{
  "failed_runs": 3,
  "groups": [
    {"error":"Database connection refused","run_ids":[101,103]},
    {"error":"Missing environment variable","run_ids":[102]}
  ],
  "evidence_ref":"session-123"
}
```

The recipe requires implementation against real upstream schemas. Error grouping can suggest a cause. The model interprets evidence and can request original logs through a retrieval tool. Define scope, run count, time range and authorization explicitly.

## How the gateway chooses tools

Read upstream schemas at connection time and maintain a local registry. Expose curated recipes with clear inputs and descriptions. For unfamiliar tasks, offer tool discovery and access to original schemas. Keyword search can suggest tools, while a model or explicit recipe chooses the sequence. A schema alone does not establish a safe or correct workflow.

## Where tokens could be saved

- Shorter tool definitions can reduce model input when the host actually sends those definitions. Preserve required parameters, constraints and action guidance.
- A compact recipe call can reduce generated tool arguments and intermediate model turns. Translating a request after the model generates it cannot recover already consumed tokens.
- Local Python filtering, fetching and grouping uses zero LLM tokens directly. The model still consumes tokens when it calls the recipe and reads its result.
- Returning concise evidence can reduce input tokens. More model follow-up calls can offset the saving.
- Fewer model turns can reduce repeated context input. Host caching and compaction affect actual totals and costs.

## Illustrative accounting

These numbers are hypothetical and should be tested. They exclude shared system prompts and schema overhead for this simplified example.

| Activity | Without | With |
| --- | ---: | ---: |
| Generated tool requests | 1,000 | 200 |
| Model input from results and repeated history | 20,000 | 3,000 |
| Local Python processing, LLM tokens | 0 | 0 |
| Final answer | 500 | 500 |
| Total | 21,500 | 3,700 |

The example saves 17,800 tokens or 82.8%. Real hosts may already batch calls or use scripts. Count actual input plus output across all model requests, including cached input once. Track cached input and estimated cost separately. Avoid double counting tool responses as an additional category on top of host input totals.

## Engineering considerations

- Keep upstream credentials in the configured server environment. Avoid logging secrets. Store metadata by default and require opt-in for response recordings.
- Preserve MCP protocol behavior, tool errors, structured content and relevant capabilities. Support one transport initially.
- Restrict recipes to authorized read operations initially. Define timeouts, pagination, concurrency limits and explicit partial-failure results.
- Retain source links and identifiers. Provide a way to retrieve full evidence. Avoid treating repeated errors as proof of a shared root cause.
- Measure gateway latency and upstream calls. Local execution can add overhead and remote requests still take time.
- Built-in agent tools bypass the gateway unless the host routes them through it. Host usage logs can provide separate totals where available.

## Proposed validation

1. Implement one GitHub workflow recipe and a transparent pass-through baseline.
2. Run matched tasks with identical model settings and fresh contexts, alternating order across multiple trials.
3. Record total input and output tokens, cached tokens, elapsed time, tool calls, errors and task correctness. Include failed runs.
4. Compare with the host using its normal tools and with a simple local script exposed as a tool. Measure schema overhead and extra discovery calls.
5. Test missing permissions, empty results, pagination, large logs and partial failures. Check that conclusions link to real evidence.

## Questions for independent reviewers

1. Can a standard MCP proxy expose these recipes with existing hosts and upstream servers? Which protocol features complicate it?
2. What information must be encoded in a recipe, and how should the system handle unfamiliar tasks?
3. When would discovery, schema compression or extra proxy calls increase total tokens?
4. Can the proposed benchmark distinguish genuine savings from context history, caching and different task success?
5. What is the smallest prototype that could validate or disprove the idea?

Please identify concrete technical blockers, likely overhead, and any assumptions requiring experiments. The proposal is unimplemented and the example savings are unverified.
