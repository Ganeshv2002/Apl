# A05 · Does APL earn its own syntax?

**Status — proposed experiment. No agent trials have run under this protocol.** This is the early comparison for checklist C03. The work package named C03 covers pure contracts later. Keep the [12 service tasks](PLAN.md#paired-evaluation) separate. They require features the current compiler lacks.

## Decision

For the same maintenance task, how much does an independently correct change cost when the agent can use comparable Rust tools? Compare enhanced Rust with APL first. Compare ordinary Rust with enhanced Rust to estimate how much of any gain came from tooling. Model familiarity with Rust is part of the real adoption cost. Charge the APL guide to the trial.

| Arm | Available to agent | Required evidence before launch |
|---|---|---|
| Ordinary Rust | Normal project, editor search, compiler, Cargo checks and public tests | Checked i64 arithmetic, identical public outputs and failure policy |
| Enhanced Rust | Same Rust project plus bounded symbol lookup, callers, contracts, source spans, structured diagnostics, counterexamples where available and a proof command | Query and diagnostic conformance fixtures, proof coverage matrix and known-bad cases |
| Current APL | Frozen APL syntax, guide, native context, check, session, build and same public tests | Same fixture matrix, output checks and proof obligations |

All arms get identical task text, business information, public examples, repair budget, file permissions and hardware limits. Supply equivalent descriptions of available commands. Keep ordinary Rust's normal diagnostics intact. Give both enhanced arms the same response size limit, citation fields and continuation behavior through thin adapters. Log unavailable capabilities. Never fake a proof or hand-author answers for one arm.

## A01 → A02 → A05

[Public pilot fixtures and offline validation](../benchmarks/agent/README.md) are available. A01 remains open pending isolation and independent grading.

1. **A01, freeze tasks.** Add a versioned public manifest under benchmarks/agent with fixture hashes, allowed paths, expected observations, obligations, budgets, tool versions, seeds and a pinned repository revision. Keep gold solutions, private variants, mutation oracles and the independent evaluator outside the checkout. Freeze the later T01–T12 specifications separately. No need to build a service for this pilot.
2. **A02, verify measurement.** Run a synthetic accepted change, timeout, failed repair, duplicate event and missing usage through the runner. Check totals against hand calculations and [the ledger](../tools/experience.py). Persist model version, harness revision, pairing ID, arm order, cache usage, tool calls, proof time and wall time in a separate trial manifest. The existing reducer alone cannot establish pairing or validation.
3. **A05a, build the strongest usable Rust baseline.** Start with normal Rust source and compiler JSON. Resolve symbol definitions and references with a pinned Rust analysis tool. Add an adapter to report callers, source, intent, architecture and business rules from the checkout. Run the same query suite on APL. Include ambiguous names, stale anchors and irrelevant files. Never return hidden expectations.
4. **A05b, qualify the proof tools.** Try [Verus](https://github.com/verus-lang/verus) for contracts over supported Rust, [Kani](https://github.com/model-checking/kani) for harness-based checks and [Prusti](https://github.com/prusti/prusti) as an alternative contract adapter. Record exact versions, compatible toolchains, trusted assumptions, authoring effort and unsupported constructs. Choose the primary configuration on disjoint calibration tasks before measuring outcomes. Verify the actual changed implementation. A detached proof of a hand-translated copy does not qualify. If annotations change the dialect, report that explicitly and retain an idiomatic Rust tooling-only control.
5. **A05c, validate parity.** For every obligation compare input domains, overflow, division, call requirements, branch reachability and completeness. Distinguish all-input proof, bounded exploration, runtime guard and test. Report bounds and unwinding checks. A bounded result only qualifies for an identical demonstrably exhausted domain. If parity fails, publish the gap and a separate tools-only analysis. Leave the language decision open.
6. **A05d, run and decide.** Use fresh worktrees, independent sessions, randomized balanced arm order and an external validator. Publish attempted counts, failures, paired effects, uncertainty, tool setup cost and a decision record. Do not change the compiler or tune prompts mid-batch. No paid runs are authorized by this document.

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

## Analysis and stop rules

- Proposed pilot size is six tasks × three arms × two model families × three fresh repetitions = **108 primary trials**, of which 90 are edits. Report added controls and follow-ups separately. Calibrate limits on unrelated examples, then freeze them. Starting ceilings per trial are 40,000 total model tokens, 40 tool calls, three repairs and 15 minutes. At these ceilings even the primary pilot could consume 4.32 million tokens. Start with a no-model dry run.
- Within each model family, divide total recorded input plus output tokens across **all** edit attempts by accepted changes. Include docs, tool replies and failed retries once. Track billed cost separately. Missing usage makes that comparison unknown. Zero accepted edits makes the ratio undefined. Report first-pass and final acceptance, critical breaches, repairs, median and p95 wall time, and unrelated changes. Keep model-specific tokenizers separate.
- Pair by task, variant, model and repetition. Resample task clusters with all arms together, 10,000 draws and a frozen seed. Publish paired 95% intervals, per-task effects and raw counts. Five edit families make this a screening experiment. Do not claim general superiority from it.
- **Continue to held-out confirmation** only if each family has at least 30% fewer tokens per accepted edit than enhanced Rust, no lower observed acceptance and no critical breach. Freeze an unseen repository set and sample size from pilot variance before running it. Require the same targets and intervals supporting savings and no acceptance loss before broad expansion. Report model disagreement separately.
- **Invest in Rust tooling** if enhanced Rust matches or beats APL in correctness and cost on confirmation. Preserve APL as an experimental verified subset. **Inconclusive** covers mixed outcomes, weak controls, missing data and intervals spanning incompatible decisions. Resolve the identified uncertainty before expanding syntax. Record the decision even when negative.
- Keep the [existing microbenchmarks](../benchmarks/verified.md) as regression checks. Reopen backend optimization only for an observed workload bottleneck. Later D04 uses matched offered load, error rates, memory, cold builds, cancellation and service latency. Host-loop timings cannot answer this experiment.
