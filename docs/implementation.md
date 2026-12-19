# General-purpose APL implementation plan

**Planning only.** [Usage](usage.md) describes shipping syntax. [The comparison](rust-comparison.md) comes before extensions. [The task register](../plan/tasks.tsv) tracks research packages. The steps below split those packages into implementable changes. Package completion still requires every mapped checklist item.

## Handoff for Claude, Codex or another agent

1. Start from GitHub main. Read AGENTS.md and run `python3 tools/plan.py`. The next task is A01 while the checklist is empty. Read [the comparison protocol](rust-comparison.md) before implementing anything. The baseline for language behavior is [76d658a](https://github.com/Ganeshv2002/Apl/commit/76d658a9c66cb3892cf91992209e91b992c88f0e).
2. First patch a public fixture manifest and validator for P01–P06 with separate T01–T12 specifications. Include a valid and a deliberately corrupt manifest test. Never commit private cases or use public examples as held-out results. Finish negative controls and evaluator isolation before claiming A01.
3. Next instrument A02. A03 and A04 may freeze current grammar and diagnostics without introducing syntax. Run A05 before B01. The task selector checks completion, not scientific outcomes. A completed comparison with a negative or inconclusive decision still pauses language expansion. Attach the decision to checklist C03 and link it from this page.
4. For each milestone record base revision, exact commands, skips, minimized failures, evidence, decision and next unblocked task in the commit or linked report. Run `python3 -m unittest discover -s tests -v`, inspect skips, commit the scoped patch, push and verify main. Preserve existing changes and historical results.

## What is already implemented

Checked i64 arithmetic, comparison predicates, lazy if/else expressions with branch-specific proof obligations, functions, immutable Int records, fixed lists of 1–64 integers, expanded folds, scoped OS threads, command-line inputs and a session proof cache. Conditions do not give users first-class Bool values. A fold expands a finite sequence and provides no rule for arbitrary loops. Only a single file is compiled. See [examples](../examples) and [tests](../tests/test_compiler.py).

## Foundation before feature work

**B01–B02 · One production front end.** The native parser currently resolves names, emits Rust and creates proof nodes during parsing. The Python parser, emitter and verifier duplicate much of that work. Move incrementally.

1. Freeze CLI exit codes, JSON schemas, source locations, evaluation order and representative generated behavior. Snapshot valid and invalid cases including branch guards, record layouts, failed session recovery and concurrent groups. Add a minimum of 1,000 seeded differential expressions and keep minimized mismatches.
2. Extract Rust lexing and parsing into source-spanned syntax nodes. Resolve names to stable symbol IDs, then produce a typed representation with explicit branches, calls, effects, moves and cleanup. Validate it before use. Give proof generation and backend lowering independent traversals. Compare old and new outputs while migrating one construct at a time.
3. Expose versioned inspect, check, run and context operations over the native CLI. Make Python a client and keep a small independent evaluator for the old subset plus independent domain oracles. New language syntax belongs in Rust once. Retire duplicate production paths only after compatibility, documented CLI installation and golden tests pass. A common parser makes independent source-level negative tests more important.
4. Cache by semantic representation, referenced type layouts, transitive dependencies, compiler and solver settings. Invalidate inlined body changes. Skip caller proofs on unchanged contracts only after modular proof isolation is demonstrated. Compare every warm result to a clean rebuild through renames, removals and failed proofs. Keep presentation metadata in a separate index.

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
