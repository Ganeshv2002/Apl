# Claude merge compared with P0–P2

The baseline is 34b5c71 and the roadmap is 80c96a1. The tested PR heads had
identical trees to their respective merges. Both used rustc 1.85.1 -O and Z3 4.13.3
on the same Linux host. See [samples](workflow-results.json).

## Context retrieval

Across the same 14 symbols in eight top-level examples, the baseline agent context
response used 1,994 o200k_base tokens per sweep. Each row is a separate sweep
with one fresh Python process per lookup. The script checks shared fields for equality.

| Requested detail | New response tokens | Change |
|---|---:|---:|
| Location | 350 | −82.4% |
| Signature and context | 763 | −61.7% |
| Contracts and effects | 1,156 | −42.0% |
| Dependencies and impact | 1,435 | −28.0% |
| Full code and revision | 2,802 | +40.5% |

These are different payloads. The old card includes a return expression and revision.
L0–L3 omit those. L4 includes the whole function. Fetching L2 then L4 for every
symbol costs 3,958 response tokens. Median L2 latency increased from 43.5 to 50.4 ms.
This experiment excludes model input prompts, retries, tool calls and task outcomes.
It cannot establish a cost reduction per accepted change.

## Verification

Same 12-function workload and invalidation assertions as reuse.py. One warmup,
12 samples per case per build, alternating build order. Fresh compiler processes.
Median cached times in milliseconds were 35.91 → 31.03 for a leaf edit,
10.29 → 10.55 unchanged and 20.29 → 21.75 for a main edit. The proof cache
predates this change. Both versions rechecked exactly the same functions.
These mixed timing differences on a shared host do not establish a speedup.

## Reproduce

Use separate checkouts at the two commits. In each run
`mkdir -p build && rustc --edition=2021 -O compiler/aplc.rs -o build/aplc`.
Copy compare_workflow.py from this benchmark branch into the roadmap checkout.
With tiktoken 0.14.0 installed, run from the roadmap checkout
`python3 benchmarks/agent/compare_workflow.py /path/to/baseline`.
Output goes to build/workflow-results.json. No frozen evaluator files change.
