# Development and validation record

## 2026-12-18

- A prototype and development smoke tests were completed before the independent
  acceptance fixture pool was frozen. The original protocol called for freezing
  held-out identities before algorithm development. The acceptance pool was
  generated as 60 novel synthetic cases before pilot analysis and its identities
  and grading-file hashes were frozen. No held-out performance measurements
  were performed. This amendment records the changed order of operations.
- The official GitHub CLI 2.108.0 and GitHub MCP Server 2.4.1 distributions were
  downloaded from their official release pages, checked against release asset
  SHA-256 digests, and tested against the local replay API. The pinned host is
  Codex CLI 0.178.0-alpha.5 for the development pilot, with model
  `gpt-6.2-sol` and low reasoning effort.
- The development pilot uses tasks 0, 1, 2, 4, 8, 12, 16 and 19 and three
  repetitions for each of the five arms. The schedule and implementation hash
  are stored in its result manifest.
- The offline evidence-budget implementation uses a preloaded o200k_base
  tokenizer when available. Without a verified cache, it reports a conservative
  ASCII-byte upper bound. The pilot config points all TokenLab invocations to
  the same preloaded cache.
- Trial agents receive only the replay API endpoint and task prompt, and the
  fixture server provides disposable credentials. The Windows host sandbox
  and automatic reviewer govern network and filesystem access. The runner
  instructs agents to use the fixture and records tool traces for audit. This
  development host does not supply a separate physical isolation boundary
  for the grading corpus. Stronger network and filesystem isolation should
  be established before interpreting the independent run as a rigorous
  benchmark.
- Subscription usage is observable through the desktop account's shared usage
  windows. The Codex JSONL token metrics are per execution, while subscription
  quota is shared across account activity. Raw model tokens cannot establish
  exact subscription usage or estimated API billing.

The held-out acceptance schedule requires an approved spending ceiling and
pilot-based sample-size estimate. A frozen corpus alone provides no performance
evidence.
