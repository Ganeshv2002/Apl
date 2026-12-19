# General-purpose APL implementation plan

**Keep Rust for code generation.** APL owns the language rules and proofs. Rust turns the generated program into a native executable. The [compiler guide](compiler-foundation.md) covers the shared front end and its limits.

| Question | Current decision |
|---|---|
| Can agents maintain APL more cheaply? | [Run the enhanced Rust comparison](rust-comparison.md) before expanding syntax. |
| What can move ahead now? | Improve contracts, remove duplicate compiler work and test proof designs. |
| What would justify another backend? | A repeatable bottleneck in realistic builds or a required target that Rust cannot serve. |
| Where is the current language defined? | [Usage and grammar](usage.md) and [running examples](../examples). |

## Handoff for Claude, Codex or another agent

1. Read AGENTS.md and run `python3 tools/plan.py`. Check the [task register](../plan/tasks.tsv) before changing any checklist status.
2. Resume [A01 evaluator isolation](../benchmarks/agent/README.md). The public fixtures, balanced schedule and offline ledger exist. Real worker isolation, trusted grading and usage capture remain open.
3. Use the frozen language revision for A05. The task selector cannot interpret results. Record the decision at checklist C03. A negative or inconclusive result pauses syntax expansion.
4. Run `python3 -m unittest discover -s tests -v`. Report skips, preserve failing cases, commit scoped changes and verify the remote revision.

## What is already implemented

APL handles checked i64 arithmetic, functions, immutable integer records, conditional expressions, lists and scoped OS threads. The compiler works on a single file and caches proofs during a session.

Two limits matter for planning. Comparisons can control a branch but cannot be stored as Boolean values. A fold expands up to 64 elements. It cannot prove a loop over a runtime-sized input.

## Foundation before feature work

| Area | Landed | Next |
|---|---|---|
| Native front end | [Parsing and declaration resolution](../compiler/frontend.rs) live outside the CLI driver. | Extend the [typed IR](../compiler/ir.rs) with control-flow and cleanup edges when new value types are approved. |
| Code generation | Native Rust owns production emission. Python delegates executable builds after reference verification. | Keep the [old emitter](../tests/reference_codegen.py) frozen for differential tests only. |
| Python compatibility | Python consumes native IR. Native token spans drive rename previews. | Keep schema compatibility tests and independent oracles. |
| Regression tests | [1,000 generated expressions](../tests/test_differential.py) exercise debug and optimized builds. | Add generated failing programs, normalized diagnostics and automatic failure reduction. |
| Incremental verification | Edits invalidate direct and transitive callers. | Add typed dependency keys for layouts, contracts and effects. Require clean-build agreement before reusing more proofs. |

## How we approach loops

[Automatic inference](compiler-foundation.md#what-invariant-inference-guarantees) now covers five fixed-fold patterns. General loops remain experimental.

Imagine a loop that adds two units per item. At the start of each iteration, the total must equal twice the number of processed items. That relationship is the **invariant**. The number of items left is the **termination measure**.

The [solver experiment](../tests/test_loop_obligations.py) checks this relationship for arbitrary admissible lengths. It assumes a nonnegative length no greater than half the signed 64-bit maximum.

| Proof question | Broken version caught |
|---|---|
| Does the invariant hold initially? | Start with one unit. |
| Does an iteration preserve it? | Add three units per item. |
| Does arithmetic stay in range? | Permit a length that overflows the total. |
| Does remaining work decrease? | Leave both cursor and total unchanged. |
| Does the exit state satisfy the requirement? | Consistently count only one unit per item. |

The experiment supplies the invariant explicitly. It has no connection to the production parser. Start with compiler-supplied rules for recognized counting patterns. For other loops, require an explicit invariant and decreasing measure or report the unproved obligation. Reject an unsupported or inconclusive total proof.

## Seven workstreams after a positive decision

These are proposed designs. Each step ships separately with positive, negative, runtime, diagnostic, clean-versus-incremental and agent lookup tests. The examples in this plan do not change the grammar.

### 1. Values and types · B03, C01, E03

- Introduce Bool literals and comparisons as values. Add short-circuit operators and equal-type branches. Reject implicit integer truthiness. Prove division in a guarded right operand only when reached.
- Keep Int as checked signed 64-bit. Add unsigned widths, checked conversions and explicit widening first. Give money fixed scales with explicit rounding before considering floating point. Test minimum and maximum values, mixed signs, overflow, rounding ties and division by zero. Reject unsupported numeric proofs.
- Define owned immutable UTF-8 strings with escapes, equality, concatenation and distinct byte and scalar counts. No implicit byte indexing. Specify invalid decoding as a typed failure. Start with runtime checks for text operations outside the proof model. Check empty, multibyte, combining and invalid input cases.

### 2. Structured errors · B03, C01

- Add tagged variants, exhaustive pattern matching and Result and Option. Require explicit propagation or handling. Keep compiler errors, failed contracts, cancellation and recoverable domain failures distinct.
- Lower each exit to a cleanup edge. Begin with owned resources, shared reads and one exclusive writer. Reject use after move, borrow escape and silently dropped results. Verify postconditions per variant. Inject errors at each acquisition and assert exactly one release in reverse order.

### 3. Modules, imports and packages · B03–B05, E04

- Resolve explicit exports from workspace-local modules. Assign stable qualified IDs and reject duplicate exports, cycles, ambiguous imports and paths escaping the package root. Index definitions, reverse callers, contracts and tests across files.
- Add manifests, local dependencies and exact locked revisions with content digests. Require reproducible offline builds and explicit dependency updates. Defer a registry and build scripts. Test diamond dependencies, incompatible versions, stale locks, renamed exports and a private body change that should leave unrelated modules cached.

### 4. Dynamic collections and loops · B03, C01, C03, E03

- Start with owned vectors, immutable slices and maps with deterministic iteration. Specify key equality and duplicate insertion. Return Option for missing values. Enforce safe bounds, prohibit structural mutation during iteration and make allocation limits explicit.
- Add bounded iteration over a snapshot length. Prove index bounds and progress using remaining length. Introduce local mutation only with exclusive ownership and explicit state joins. Then support general loops with invariants and a decreasing measure for total correctness.
- For a sum over nonnegative amounts, use a cursor i and length n. Maintain 0 ≤ i ≤ n and accumulator equal to the mathematical sum of the prefix before i. Require the full sum to fit Int or return a typed overflow. The measure n − i must be nonnegative and strictly decrease on every back edge including continue. Test empty lists, maximum totals, one-past-end, skipped increments and a broken invariant.
- Generate distinct obligations for initialization, preservation under the guard, arithmetic and bounds safety, exit implying the postcondition, and termination. Model break and early return separately. First support linear arithmetic and simple prefix lemmas. If the solver cannot prove a lemma, surface unknown. Finite examples cannot discharge general obligations.

### 5. Interfaces and composition · B03, C03, E03

- Retain records and named functions. Add explicit interfaces over behavior, one unambiguous implementation per type and interface, and composition through fields or parameters. Begin with static dispatch. Defer inheritance and runtime dispatch until real tasks justify them.
- Check that implementations accept every input admitted by the interface, honor its postconditions and add no undeclared effects. Include implementation and contract dependencies in context and cache invalidation. Test conflicting implementations, stricter preconditions and replacing a real store with an in-memory adapter.

### 6. File, HTTP and database access · C01–C03, D02, E04

- Define explicit capabilities and effects. Start with synchronous, root-scoped file access and bounded reads. Separate byte buffers from text decoding. Test path escapes, partial writes, invalid text and cleanup on errors.
- After task cancellation exists, add HTTP with deadlines, size limits, destination policy and typed transport versus response errors. Test local delayed responses, disconnects and exhaustion. Start database access with a local SQLite adapter, parameterized statements, typed rows and scoped transactions. Verify rollback on failure and distinguish unknown commit outcome from definite failure. Never automatically retry an ambiguous non-idempotent write.
- Prove pure transformations over validated input. Treat external responses and durability as assumptions. Run integration tests against temporary files, loopback services and disposable databases. Reject hidden I/O in pure contracts.

### 7. Async, cancellation and scheduling · C02, D01–D04, E02

- Specify task ownership, transferable captures, suspension and cleanup before syntax. Use an established runtime behind a narrow adapter. Separate async I/O from bounded CPU and blocking pools. Give task groups capacity limits, inherited deadlines and explicit backpressure.
- On failure, request sibling cancellation, await cleanup and report simultaneous failures in a stable order. Test cancellation before a task starts, at every suspension, while blocked on a full queue and during cleanup. Record replayable choices with a virtual clock. Check no leaked handles or unjoined children and no duplicated commits.
- Demonstrate overlapping requests on one worker, then run the original service tasks under equal load. Report throughput, p99, memory, error rate and cancellation latency. Keep the [performance thresholds](PLAN.md#paired-evaluation) separate from the agent-cost decision.

## Integration order and proof policy

After the comparison, implement the single front end, then Bool and value types, variants and modules. Add ownership before mutable collections or resource handles. Follow with bounded iteration, minimal interfaces and file access. Develop general loop proofs independently of async scheduling. Bring up structured tasks before HTTP and cancellable database calls. Exercise the whole system with the payroll preview service, then test unrelated held-out repositories.

Every result should list scope, assumptions and outstanding obligations. Distinguish total proof, partial correctness, bounded check, runtime-only, counterexample, timeout, unknown and unsupported. A required total proof fails closed for every weaker outcome. Keep existing verified builds strict. Introduce mixed-mode programs only with explicit effect boundaries and a machine-readable coverage report. Never label an entire service proved because a pure function passed.
