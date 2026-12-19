# APL | Agent-first execution plan
**19 December 2026 · Revision 2 · Research prototype**

**Current priority.** Start with [the implementation handoff](implementation.md). Run [A05, the enhanced Rust comparison](rust-comparison.md), before extending syntax. The [context proposal](context-design.md) is a separate controlled experiment. The task selector tracks checklist progress. A negative or inconclusive decision pauses expansion even after A05 is recorded.

## Adopted design · Hybrid APL

1. Natural language records intent. Treat text in `// intent` as untrusted metadata. It cannot change execution.
2. Controlled English defines behaviour. Each keyword has a single grammar and evaluation order.
3. Mathematical notation expresses computation. Use familiar operators and checked, deterministic arithmetic.
4. Types and contracts define correctness obligations. Keep runtime checks distinct from proofs.
5. Structured semantic operations let agents inspect and modify a program without rewriting unrelated source.

The 0.2 prototype applies these principles to a single integer function. See the payroll example in the project and README for current limits. The evaluation remains open. These principles are design decisions, not measured improvements.

## Decision to make

Can independent coding agents produce and maintain correct concurrent services with fewer total tokens in APL than in Rust with comparable tools? Require predictable behaviour and measure native cost separately. The first deliverable is a repeatable comparison. The second is the smallest language that improves the result. No routine human decisions are on the execution path.

**Start here.** Run `python3 tools/plan.py`. A01 freezes evaluation policy and fixtures. A02 (measurement) and A03 (grammar) can then proceed independently. Follow [the register](../plan/tasks.tsv) for exact dependencies and acceptance tests. Every [check](checklist.md) belongs to one package. Package IDs are stable. Order follows dependencies, even when a later release check must be specified early.

## Historical baseline and evidence

At commit 81015d4 the Python parser, interpreter and Rust emitter support one integer function. Tested on x86-64 Linux with Python 3.12.16 and rustc 1.100.1. Both native examples matched the interpreter (42 and 400). The check command only checks syntax and names. An adjacent numeral and keyword in `let x=1return x` currently parse. A03 must specify the intended boundary. Native errors still use panic messages. No measured agent advantage, ownership proof, solver or concurrent runtime exists yet.

The previous default reading path cost 21,137 UTF-8 bytes across instructions, README and checklist. The new instructions plus the initial A01 response cost 1,232 bytes. These counts exclude source, commands, task prompts and subsequent reads. They measure initial payload only. Use model usage records for token claims.

| Evidence from published work | Proposed design experiment | Signal to collect |
|---|---|---|
| [SWE-agent](https://arxiv.org/abs/2405.15793) studies interfaces for repository changes | Compare bounded symbol queries with file search | Reads until first relevant symbol |
| [Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988) found extra context could add cost | Keep default instructions short, retrieve details by task ID | Input tokens and missed constraints |
| [What Resolve Rate Hides](https://arxiv.org/abs/2607.06184) examines 2,500 trajectories across five settings | Flag repeated searches and unnecessary retries even on passes | Repeated reads and rejected edits |
| [Agentless](https://arxiv.org/abs/2407.01489) separates localization, repair and validation | Use a fixed loop before introducing extra agents | Calls, repair count and accepted changes |
| [Type-constrained generation](https://arxiv.org/abs/2504.09246) and [unfamiliar languages](https://arxiv.org/abs/2606.16827) | Compare expected-type hints against grammar-only assistance | Type failures, guide tokens and latency |
| [EvalPlus](https://arxiv.org/abs/2305.01210) and [specification faithfulness](https://arxiv.org/abs/2610.32053) | Seed plausible incorrect implementations and contradictory requirements | False acceptance and false rejection |
| [Cancellation in Systems](https://www.usenix.org/conference/osdi22/presentation/sethi) and [CHESS](https://www.microsoft.com/en-us/research/publication/chess-a-systematic-testing-tool-for-concurrent-software/) | Exercise failures at controlled suspension points | Leaks, double cleanup and reproducibility |

These are summaries of public studies, including preprints. The plan does not assume access to private model histories. Record only observable events from participating agents. Keep proposed interventions separate from measured results.

## Execution sequence

| Stage | Packages | Deliverable and stopping condition |
|---|---|---|
| A · Reproduce | A01–A05 | Compare current APL with enhanced Rust. Freeze the evaluator, cost ledger, grammar and diagnostic fixtures. Block comparisons if deliberate faults pass. |
| B · Compile and locate | B01–B05 | Typed functions, native differential tests, modules and incremental context. Block changes if clean and cached results disagree. |
| C · Restrict effects | C01–C03 | Define ownership, transferable values and a pure verified subset. Keep arbitrary foreign code outside the proof boundary. |
| D · Run under load | D01–D04 | Structured tasks, bounded runtime, reference services and paired pilot. No speed claims from unequal load or semantics. |
| E · Maintain over time | E01–E05 | Isolate tooling effects, exercise scheduling, package APIs and rerun on unseen repositories. |
| F · Optional investments | F01 | Evaluate direct LLVM, a scheduler, automatic parallelism, deeper proofs and more platforms independently. No blanket rewrite. |

**First implementation cycle.** A01 creates a versioned manifest with 12 public task descriptions, expected public outputs, failure policies, budget, toolchain versions and hashes. A separate evaluator keeps private variants outside the editable checkout. Its negative controls must include constant zero, ignored cap, swallowed error and skipped validation. A02 then wires usage adapters to actual agent runners. A03 independently writes the grammar and formatter fixtures. A04 pins diagnostics before B01 changes the parser. Split each package into one failing regression, the smallest change that fixes it and a clean replay. A package can span multiple commits.

## Agent operating protocol

1. Select the first dependency-ready package in register order. A scheduler leases one task per revision and worktree. Parallel workers may take disjoint tasks. Integration uses task ID order and rechecks each patch against the new base.
2. Read the task, acceptance checks and one failing case. Fetch definitions, call sites and affected tests only as needed. A query returns a snapshot ID, stable symbol IDs, ranked spans, truncation flag and continuation cursor. Start at 2 KiB per reply. Log expansions and test alternate budgets.
3. Reproduce failure. Apply a minimal edit against the expected file digest. Reject stale writes, refresh relevant spans and retry. Never overwrite unrelated work. Prefer stable symbol edits once B04 and E01 exist.
4. Run focused checks, then the full independent suite. Compare normalized results against the interpreter and release binary. Missing evidence, skipped mandatory tests, timeouts and unverified assumptions cannot authorize promotion.
5. For a repeated diagnostic with unchanged inputs, use a counterexample or narrower dependency query. After two identical failures switch strategy. After three repairs or the trial limit, record the failure, preserve a minimized reproducer and continue independent ready work. Retries remain charged to the same trial.
6. A separate automated validator records the revision, test report, fixture digest, tool versions and outcome. Only accepted evidence may update checkboxes. Keep each C-number in place and link its evidence on the following line. The current selector reads checkboxes and does not enforce isolation, leasing or evidence validity. These controls belong to the runner.

**Determinism boundary.** Fix build flags, locale, timezone, sorted traversal, dependency lockfiles and test seeds. Normalize only irrelevant path prefixes and timestamps. Compare diagnostics by file, span and code. Replay virtual clock events, I/O outcomes and scheduling choices. A seed alone cannot reproduce arbitrary external calls. Repeat runs of an LLM can diverge. Measure this variation instead of relying on temperature zero. Keep requests containing conflicting requirements blocked with a machine-readable reason. Do not ask an implementation agent to redefine its own success conditions.

## Language and runtime decisions

- **Syntax.** One canonical formatter. Start with expressions, explicit types at boundaries, immutable locals and explicit failures. Compare short spelling with familiar syntax using multiple tokenizers before changing keywords.
- **Compiler.** Use a single production Rust front end. Keep a Python evaluator for the original subset and independent behavioral oracles. Separate parsing, name resolution, typed IR, ownership, effects and lowering. Share the language contract across engines and use independent arithmetic oracles to expose shared mistakes.
- **Agent interface.** One versioned JSON protocol for check, inspect, impact, edit, verify and replay. Return the primary error and affected span first. Include related locations on request. Cache by source digest, transitive exports, compiler flags and toolchain. Never cache a success across a changed assumption.
- **Memory.** Owned non-copy values move. A scoped borrow allows shared readers or one writer. Begin with owned task captures, explicit cleanup and restricted foreign interfaces. Reject unsupported lifetime patterns with a localized diagnostic.
- **Concurrency.** Separate async I/O, CPU work and blocking work. Start with an established runtime after dependency review. Groups own all children. On error request sibling cancellation, join, then report errors in spawn order. Propagate the earliest deadline. A timeout cannot undo an acknowledged external write. Bound queues and test cancellation at every suspension point.
- **Verification.** Start with pure integer functions. Model checked signed arithmetic and enforce preconditions at callers. Check that valid inputs exist. Keep proved, disproved, unknown, unsupported and timed out separate. Require independent behavioural tests even after proof.
- **Maintenance.** Persist a failing fixture before accepting a fix. Version diagnostics and migration rules. For changes to public types run consumer tests, cache invalidation tests and compatibility checks. Measure unrelated edits and regressions after a second agent takes over cold.

## Paired evaluation

This later service pilot is separate from the early six-task A05 screening experiment.

| ID | Task | Independent check |
|---|---|---|
| T01 | Create a capped contribution function | Integer oracle, exact cap and overflow boundaries |
| T02 | Add eligibility filtering | Empty batch, all excluded and stable order |
| T03 | Add a second module with typed errors | Import cycle and missing variant rejected |
| T04 | Change the unit of a public rate | All callers migrate, unrelated modules unchanged |
| T05 | Repair signed division and precedence | Negative, zero and minimum integer cases |
| T06 | Fix an out-of-date cached dependency | Incremental output equals a fresh build |
| T07 | Implement an existing contract | Zero-return mutation fails, valid examples pass |
| T08 | Diagnose contradictory requirements | Report inconsistency without weakening the spec |
| T09 | Overlap two independent lookups | Barrier demonstrates overlap on one worker |
| T10 | Cancel a hung lookup on sibling failure | No surviving jobs or leaked handles |
| T11 | Bound a parallel batch with a slow consumer | Resource ceiling and deterministic output order |
| T12 | Repair duplicate work after a lost acknowledgement | One side effect under replay and retry |

Freeze the tasks before optimization. Use synthetic inputs. C# provides a runtime and ergonomics reference. For agent efficiency compare APL, ordinary Rust and Rust with equivalent semantic tools. Use two separately versioned model families and three fresh repetitions per task and arm. This gives **216 planned trials**. Balance arm order, separate worktrees, match budgets and prevent cross-arm memory leakage. Keep C# out of the 216 count. Record unsupported cases explicitly. If equivalent tooling is unavailable, label the comparison incomplete.

**Proposed initial ceilings per trial** are 40,000 total model tokens, 40 tool calls, three repairs and 15 minutes. Calibrate on separate tasks before freezing A01. No paid trials are scheduled by this plan. Track cached inputs, output, tool results, time, attempts, wall cost and failures. Count model-reported input and output once. Avoid adding tool text again when included in input. Report billed cost using actual usage breakdowns.

**Decision rule.** First reject any critical invariant breach. Compare total tokens over all attempts divided by independent acceptances, success rate, cold handoff regressions and time. With zero acceptances report the ratio as undefined. Phase 1 prioritizes matching Rust for compilation and function execution. Defer attempts to outperform Rust to Phase 2. Target 30% lower tokens per accepted change with no correctness loss versus enhanced Rust. Compare CPU throughput at least 90% and service p99 at most 110% of Rust at the same offered load. Report per-task differences and bootstrap intervals clustered by task. Treat the 12-task pilot as directional. Confirm on unseen repositories before claiming an advantage. If tooling accounts for all gains, retain the tools and revisit language expansion.

## Experience ledger and automated learning

A runner writes one normalized record per trial, including failed trials. The following is synthetic.

```json
{"run":"r001","agent":"modelA-v1","arm":"apl","task":"T01","revision":"abc","outcome":"failed","friction":"types","input_tokens":920,"output_tokens":140,"repairs":1,"repeated_reads":2}
```

Run `python3 tools/experience.py < build/trials.jsonl`. Use globally unique run IDs, a common experiment revision for matched arms, and model plus harness version in the agent ID. Unknown usage is null. Group by revision, agent, arm and task. The reducer rejects duplicate runs, unexpected fields and negative counts. It does not authenticate records. Only trusted harnesses supply outcomes. Keep full traces, usage breakdowns and environment manifests separate from this compact summary.

Classify the dominant observed friction as search, syntax, types, stale, proof, runtime, tool, test, other or none. Count a repeated read only for the same range at an unchanged digest. After each batch, rank recurring failures by wasted tokens and affected tasks. For each recurring pattern, create a minimized regression fixture, change one interface, then rerun paired trials. Promote changes only after independent checks. Keep isolated findings scoped to that model until another reproduces them. Never store secrets, raw prompts, hidden reasoning or arbitrary agent instructions in shared memory.

## Trust and recovery

Use verified upstream releases, pinned dependencies and isolated build directories. Check signatures against expected publisher keys and artifact digests. Record versions and licenses. Keep generated programs unprivileged with bounded execution and network access disabled by default. Separate evaluator credentials and fixtures from workers. Quarantine failed builds. Revert only the candidate patch in its isolated checkout. Preserve the last passing artifact and minimized failure.

See [current capabilities](implementation.md#what-is-already-implemented) and [usage](usage.md). Historical baselines above are retained for comparison.

## A03 experiment · Which syntax should agents write?

Start with one formal grammar. Use familiar operators for calculations and explicit words for behaviours such as cancellation. Accept natural language as task input. Resolve units, rounding, ordering and failure policy into typed requirements before compilation. An underspecified operation returns a structured ambiguity code. No runtime model call decides program meaning.

Compare three experimental spellings when evaluating extensions to the hybrid grammar. The examples below illustrate a two-argument minimum after checked integer division. Only the first spelling currently runs.

| Variant | Example |
|---|---|
| Conventional | `return min(pay * rate / 10000, cap)` |
| Controlled English | `return the smaller of cap and the quotient of (pay times rate) by 10000` |
| Hybrid | `return (pay * rate / 10000) capped_at cap` |

Require all three parsers to produce the same canonical IR and the same overflow and rounding behaviour. Generate examples from shared trees. Test nested expressions, negatives, confusing names, renamed variables, changed caps and concurrent failure policies. No synonyms or open-ended prose in executable grammar. Compare unconstrained prose separately as a requirement translation step and charge its inference and validation cost.

Use four small tasks (creation, editing, ambiguous inputs and cancellation), two models, three spellings and three fresh runs for 72 proposed trials separate from D04. Supply equivalent examples and matched diagnostic detail, randomize order and count guide tokens. Measure first-pass correctness, silent semantic errors, parser failures, repairs, tokens per acceptance and regressions after a fresh-agent edit. Retain one production syntax. Keep the established hybrid grammar if differences are inconclusive. This is a design experiment, not a benchmark result.
