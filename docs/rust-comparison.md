# A05 · Does APL earn its own syntax?

**No live trials yet.** [The offline pilot](../benchmarks/agent/README.md) prepares 108 jobs. The [later service experiment](PLAN.md#paired-evaluation) is separate.

## What would change our decision?

The main comparison is APL against Rust equipped with equivalent tools. Ordinary Rust tells us what the tooling alone contributes. Charge each agent for the instructions it reads, including the unfamiliar language guide.

| Outcome | Action |
|---|---|
| Both model families use at least 30% fewer tokens per accepted edit in APL, with no drop in observed acceptance and no critical breach | Confirm on unseen repositories. |
| Enhanced Rust matches or beats APL on correctness and cost in confirmation | Invest in the tooling and retain APL as an experimental subset. |
| A control is missing, model families disagree or the result is uncertain | Keep the decision open and address the specific uncertainty. |

A faster generated binary cannot answer the maintenance question. Keep [performance measurements](../benchmarks/verified.md) for regressions.

## What each agent receives

| Arm | Available to agent | Required evidence before launch |
|---|---|---|
| Ordinary Rust | Normal project, editor search, compiler, Cargo checks and public tests | Checked i64 arithmetic, identical public outputs and failure policy |
| Enhanced Rust | Same Rust project plus bounded symbol lookup, callers, contracts, source spans, structured diagnostics, counterexamples where available and a proof command | Query and diagnostic conformance fixtures, proof coverage matrix and known-bad cases |
| Current APL | Frozen APL syntax, guide, native context, check, session, build and same public tests | Same fixture matrix, output checks and proof obligations |

All arms get identical task text, business information, public examples, repair budget, file permissions and hardware limits. Supply equivalent descriptions of available commands. Keep ordinary Rust's normal diagnostics intact. Give both enhanced arms the same response size limit, citation fields and continuation behavior through thin adapters. Log unavailable capabilities. Never fake a proof or hand-author answers for one arm.

## A01 → A02 → A05

[Public pilot fixtures and offline validation](../benchmarks/agent/README.md) are available. A01 remains open pending isolation and independent grading.


### A01, freeze tasks

Add a versioned public manifest under benchmarks/agent with fixture hashes, allowed paths, expected observations, obligations, budgets, tool versions, seeds and a pinned repository revision. Keep gold solutions, private variants, mutation oracles and the independent evaluator outside the checkout. Freeze the later T01–T12 specifications separately. No need to build a service for this pilot.

### A02, verify measurement

Run a synthetic accepted change, timeout, failed repair, duplicate event and missing usage through the runner. Check totals against hand calculations and [the ledger](../tools/experience.py). Persist model version, harness revision, pairing ID, arm order, cache usage, tool calls, proof time and wall time in a separate trial manifest. The existing reducer alone cannot establish pairing or validation.

### A05a, build the strongest usable Rust baseline

Start with normal Rust source and compiler JSON. Resolve symbol definitions and references with a pinned Rust analysis tool. Add an adapter to report callers, source, intent, architecture and business rules from the checkout. Run the same query suite on APL. Include ambiguous names, stale anchors and irrelevant files. Never return hidden expectations.

### A05b, qualify the proof tools

Try [Verus](https://github.com/verus-lang/verus) for contracts over supported Rust, [Kani](https://github.com/model-checking/kani) for harness-based checks and [Prusti](https://github.com/prusti/prusti) as an alternative contract adapter. Record exact versions, compatible toolchains, trusted assumptions, authoring effort and unsupported constructs. Choose the primary configuration on disjoint calibration tasks before measuring outcomes. Verify the actual changed implementation. A detached proof of a hand-translated copy does not qualify. If annotations change the dialect, report that explicitly and retain an idiomatic Rust tooling-only control.

### A05c, validate parity

For every obligation compare input domains, overflow, division, call requirements, branch reachability and completeness. Distinguish all-input proof, bounded exploration, runtime guard and test. Report bounds and unwinding checks. A bounded result only qualifies for an identical demonstrably exhausted domain. If parity fails, publish the gap and a separate tools-only analysis. Leave the language decision open.

### A05d, run and decide

Use fresh worktrees, independent sessions, randomized balanced arm order and an external validator. Publish attempted counts, failures, paired effects, uncertainty, tool setup cost and a decision record. Do not change the compiler or tune prompts mid-batch. No paid runs are authorized by this document.

## Six matched tasks using existing syntax

| ID | Change request | Private oracle should cover |
|---|---|---|
| P01 | Locate the invoice credit rule and identify its callers | Correct definition, caller and unit, distractor symbols, no edits |
| P02 | Add a ceiling to an invoice adjustment | Zero, equality, excess credit, maximum integer, units |
| P03 | Repair signed division with a zero fallback | Negative truncation, unreachable trap, minimum integer, only admissible divisors |
| P04 | Migrate a rate across a helper chain | All callers updated, untouched unrelated helper, intermediate overflow |
| P05 | Fix a bounded batch reduction | Single and full fixtures, order-sensitive reducer, final-element overflow |
| P06 | Repair an edit that invalidates a caller's contract | Unchanged public contract, transitive caller, independent clean rebuild |

P01 is a retrieval task. Score it separately by accuracy, time and tokens to first correct source span. Exclude it from the change denominator. Create fresh domain variants instead of copying the public examples. Each edit gets a fixed follow-up maintenance request in a fresh session on accepted patches. Report follow-up survival and cost separately, with attrition by arm.

## Reject a bad evaluator first

Use a trusted build entry point, read-only tests, isolated output, no worker network and explicit limits. Validate exact allowed diffs and regenerate outputs from source. Seed constant zero, missing cap, swapped units, weakened precondition, skipped tests, stale binary, hard-coded defaults, timeout and swallowed error. Every mutant must fail and known-correct solutions must pass all arms. A harness defect invalidates the affected block. Preserve it in the audit log and repeat the entire matched block after a versioned fix. Ordinary failed attempts remain charged.

## Trial budget

| Item | Proposed limit |
|---|---:|
| Model tokens per attempt including repairs | 40,000 |
| Tool calls | 40 |
| Repairs | 3 |
| Wall time | 15 minutes |

Six tasks, three arms, two model families and three repetitions give 108 trials. The primary batch ceiling is 4.32 million tokens. Use disjoint calibration tasks before finalizing budgets. No paid trials are scheduled by this plan.

## Scoring

**Finding code.** Score the 18 P01 trials separately. Measure accuracy, time and tokens to the first correct source span.

**Editing code.** For the 90 edit trials, divide total input and output tokens across all attempts by independently accepted changes. Include documentation, tool replies and retries once. Keep model families separate. Missing usage makes the result unknown. Zero accepted changes leaves the ratio undefined.

**Quality.** Publish first-pass and final acceptance, critical breaches, repairs, unrelated changes, billed cost and median and p95 time. Report follow-ups separately to expose regressions during handoff.

**Uncertainty.** Match task, variant, model and repetition. Resample whole task clusters with all arms together, using 10,000 draws and a frozen seed. Publish per-task results, raw counts and paired 95% intervals.

Five edit families support a screening decision only. Freeze unseen repositories and the confirmation sample size using pilot variance before running confirmation. Require the same savings target and intervals supporting savings and no acceptance loss before expanding syntax.

D04 later checks throughput, errors, memory, cold builds, cancellation and latency at matched offered load.
