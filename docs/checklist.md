# APL | Language design and release checklist

**Artificial Intelligence Programming Language · 19 December 2026 · Proposed design**  
The goal is to reduce the cost of correct agent-written changes while delivering native performance and integrated concurrency familiar to .NET developers. No implementation or performance results are assumed.

Use this as a GitHub task list. Mark a box complete only when its test or design record is linked. **P0** establishes semantics and a working prototype. **P1** supports a service pilot. **P2** requires evidence before further investment. Section references identify relevant research. Feature choices and thresholds are engineering proposals.

## First demonstration

Build a payroll preview service. Concurrently fetch a plan and a participant record, calculate contributions in integer cents across a bounded batch, then return results in input order. Use synthetic data and local test servers. The business rule for this experiment is deliberately simple. For nonnegative pay and a rate from 0 through 10,000 basis points, return the smaller of the cap and the rounded-down contribution. Reject invalid inputs.

For pay of 10,005 cents and a rate of 500 basis points, the result must be 500 cents with a cap of 600 and 400 cents with a cap of 400. Inject a hung lookup, a malformed response, overflow in a naive intermediate multiplication, a child failure during cleanup and duplicate retry attempts. Require correct results or typed failures, no surviving child jobs and no leaked connections.

## 1 · Set the baseline before inventing syntax
Research — A, C, S, AA

- [ ] C01 **P0** Freeze identical fixtures, error policies, payloads and observable outputs for APL, Rust and C#. Include new features, multi-file changes, debugging and cancellation repairs.
- [ ] C02 **P0** Implement the Rust reference with async I/O and parallel computation. Use C# Tasks and bounded parallelism as the API usability reference.
- [ ] C03 **P0** Give Rust equivalent symbol queries and structured compiler feedback. Compare plain Rust, enhanced Rust and APL under equal budgets.
- [ ] C04 **P0** Write a compact language guide with runnable examples, negative examples and a grammar. Include documentation tokens in cost. Test unfamiliar models in fresh sessions.
- [ ] C05 **P0** Freeze hidden tests and expected contracts outside the agent's editable tree. Seed incorrect patches and confirm the evaluator catches them.
- [ ] C06 **P1** Compare agents with and without each of semantic queries, structured errors and constrained generation. Change only one feature per comparison.

## 2 · Specify the smallest useful language
Research — E, F, J

- [ ] C07 **P0** Publish a versioned grammar, lexical rules, precedence and evaluation order. Round-trip parsed programs through one canonical formatter.
- [ ] C08 **P0** Define immutable bindings, explicit mutation, functions, branches, loops and returns. Reject uninitialized reads and missing returns.
- [ ] C09 **P0** Include booleans, fixed-width integers, records, tagged unions, Option, Result and exhaustive matching. Reject missing variants.
- [ ] C10 **P0** Specify signedness, conversions, overflow, division by zero and rounding. Require identical debug, release and verifier behaviour at boundaries.
- [ ] C11 **P0** Define UTF-8 strings, byte buffers, arrays, slices and bounds failures. Test invalid input and Unicode boundaries.
- [ ] C12 **P0** Separate recoverable errors, cancellation and fatal failures. Specify cleanup guarantees for each exit path.
- [ ] C13 **P0** Define modules, imports, visibility and stable exported signatures. Reject ambiguous names and report import cycles with a path.
- [ ] C14 **P1** Add restricted generics and interface constraints. Measure generated code size and reject ambiguous implementations.
- [ ] C15 **P1** Specify floating-point behaviour before exposing floats to verified code. Test NaN, infinity and signed zero.

## 3 · Design ownership and concurrency together
Research — D, E, F, U

- [ ] C16 **P0** Choose move-by-default for owned resources and explicit cheap copies for scalars. Reject use after move, double close and escaping locals.
- [ ] C17 **P0** Start with scoped shared reads or one exclusive write. Test both valid disjoint reads and rejected aliases.
- [ ] C18 **P0** Require task captures to be transferable and shared references to be safe for concurrent access. Test nested records containing a nontransferable handle.
- [ ] C19 **P0** Start with owned inputs to spawned tasks. Reject unproven borrows across suspension and task escape. Show the offending capture and a safe rewrite.
- [ ] C20 **P0** Specify destruction order and handle partially initialized objects. Count exactly one release per acquired resource on all supported exits.
- [ ] C21 **P0** Define visibility after join, channel handoff and lock release. Keep raw pointers and low-level atomics internal until their memory model is specified.
- [ ] C22 **P1** Provide a safe synchronization library. Reject or flag locks held across await. Test lock-order inversion separately from data races.
- [ ] C23 **P1** Audit native libraries and foreign calls for lifetime, thread affinity and allocator ownership. Document the assumptions each safe wrapper depends on.

## 4 · Make concurrency a standard language experience
Research and references — N, H, Q, Y, Z, I

- [ ] C24 **P0** Define when an async call starts, when it suspends and who owns its result. A trace test must distinguish creation, scheduling and joining.
- [ ] C25 **P0** Provide a scoped task group with explicit concurrent start and join. No child survives normal return, early return or error.
- [ ] C26 **P0** Specify sibling cancellation and simultaneous failures. Preserve secondary cleanup errors. Test two children failing before either observes cancellation.
- [ ] C27 **P0** Propagate parent cancellation and the earliest deadline. Use a monotonic clock. Test cancellation before start, during a wait and after completion.
- [ ] C28 **P0** Treat timeout as a cancellation request. Report slow cleanup separately. Confirm a noncooperative child cannot silently escape its scope.
- [ ] C29 **P0** Provide asynchronous timers and sockets. Prove overlap with a barrier at two local servers and verify a timer progresses on one worker.
- [ ] C30 **P0** Provide bounded parallel map and reduction for CPU work. Check concurrency limits, ordered output, empty batches and non-associative reductions.
- [ ] C31 **P0** Provide typed bounded channels. Specify full, closed and cancelled states. Wake blocked senders and receivers during shutdown.
- [ ] C32 **P0** Give asynchronous, CPU and blocking work explicit execution budgets. Stress all three together and measure timer delay and queue growth.
- [ ] C33 **P1** Define overload admission, fairness and graceful shutdown. A slow consumer must trigger backpressure or explicit rejection within a configured memory budget.
- [ ] C34 **P1** Support wait-all and first-success policies with explicit loser cleanup. Test ties, total failure and cancellation during selection.
- [ ] C35 **P1** Document cancellation after an external write. Simulate a lost acknowledgement and verify an idempotent application retry does not duplicate the write.
- [ ] C36 **P1** Expose task trees, queue depth, wait reasons, cancellation latency and blocked workers. Reconstruct a stalled request from its trace.

## 5 · Verify what the agent changes
Research and references — F, J, T, X, R

- [ ] C37 **P0** Support preconditions, postconditions and assertions for pure integer functions. Check callers as well as bodies. Test an invalid rate and an incorrect cap.
- [ ] C38 **P0** Model finite-width arithmetic accurately. Reject an intermediate overflow even when the mathematical final result fits.
- [ ] C39 **P0** Distinguish proved, disproved, unknown, unsupported and timed out. Only a proof passes the verified build. Replay concrete counterexamples where available.
- [ ] C40 **P0** Detect contradictory preconditions and unreachable success paths. Require valid examples and deliberately wrong implementations that the specification must reject.
- [ ] C41 **P0** Protect specifications, verifier flags, trusted assumptions and hidden tests through external permissions. Reject a patch that weakens a contract or skips verification.
- [ ] C42 **P0** Enforce a pure subset. A pure function calling an indirect I/O wrapper must fail. Keep database atomicity and isolation as separate integration obligations.
- [ ] C43 **P1** Add loop invariants, termination measures and mutation permissions. Distinguish partial correctness from termination in output.
- [ ] C44 **P1** Emit a verification manifest covering source revision, assumptions, solver, runtime, compiler and foreign code. Invalidate dependent proofs when assumptions change.
- [ ] C45 **P1** Check task protocols against a small state model. Report bounds and unexplored behaviours. A sequential function proof alone gives no concurrency guarantee.

## 6 · Give agents a compiler interface
Research — A, B, S, AA, T

- [ ] C46 **P0** Emit versioned JSON diagnostics with code, location, expected and actual types, related locations and supported repairs. Keep the human-readable version consistent.
- [ ] C47 **P0** Query definitions, references, callers, types, effects, contracts and impacted tests by symbol. Return a revision identifier and flag incomplete results.
- [ ] C48 **P0** Offer incremental checking for partial edits. Compare the result after a dependency change with a clean rebuild to catch stale diagnostics.
- [ ] C49 **P0** Return a bounded context bundle for one change. Include public dependencies and examples. Test that unrelated modules stay out.
- [ ] C50 **P1** Add transactional rename, replace-body and change-signature edits with a preview. Reject stale revisions and roll back failed edits without losing comments.
- [ ] C51 **P1** Add expected-type and valid-completion queries. Measure type-error reduction, wall time and hidden-test success separately.
- [ ] C52 **P1** Provide one CLI for format, check, verify, test, build, inspect and replay. Test the same requests through editor and agent clients.
- [ ] C53 **P1** Run generated builds and tests with bounded CPU, memory, disk and time. Verify unapproved network access, host secrets and protected files remain inaccessible.

## 7 · Generate and validate native code
Research and reference — K, L, R

- [ ] C54 **P0** Lower source to a typed intermediate representation with source spans, explicit moves, cleanup edges and suspension points. Check the representation before code generation.
- [ ] C55 **P0** Start with one native target and one backend. Proposed route is generated safe Rust plus an integrated runtime on Linux x86-64. Map backend errors to APL source.
- [ ] C56 **P0** Specify layouts, alignment, calling conventions and allocation behaviour at module boundaries. Check sizes and offsets in an interoperability test.
- [ ] C57 **P0** Compare generated executables against a small independent reference evaluator on well-defined random programs. Minimize every disagreement into a regression test.
- [ ] C58 **P0** Compare debug and optimized builds on checked arithmetic, cancellation and cleanup. Preserve observable errors across optimizations.
- [ ] C59 **P1** Profile hidden copies, allocations, suspended task size and executable growth. Require evidence before introducing a custom optimizer.
- [ ] C60 **P1** Use bounded translation validation on supported IR transformations if generating LLVM directly. Keep excluded cases visible in reports.

## 8 · Make a service deployable and diagnosable
Research — I, Q, U, Y. Packaging and platform choices are engineering recommendations.

- [ ] C61 **P0** Ship a minimal standard library for collections, errors, buffers, clocks, tasks and local I/O. Run examples as tests.
- [ ] C62 **P0** Include unit, integration, compile-fail, property and regression tests. Exercise invalid programs as often as successful examples.
- [ ] C63 **P0** Record scheduling decisions, virtual time and external event order. Reproduce a known cancellation failure from a trace on the same build.
- [ ] C64 **P1** Explore bounded task schedules with simulated I/O. Seed deadlock, lost wakeup and close-versus-send bugs. Report explored limits and missed bugs.
- [ ] C65 **P1** Add manifests, dependency locking, checksums and reproducible toolchain versions. Build a pinned project offline from a populated cache.
- [ ] C66 **P1** Ship stack traces, source maps, contextual logs and a profiler path. Locate an injected fault in generated async code from the original source.
- [ ] C67 **P1** Integrate maintained HTTP, TLS, serialization and database libraries. Test malformed bodies, connection exhaustion and transaction rollback.
- [ ] C68 **P1** Provide a small C ABI and .NET wrapper. Test string ownership, error transfer, cancellation and repeated calls without leaks.
- [ ] C69 **P1** Publish versioning, compatibility, deprecation and migration rules. Rebuild an older example and diagnose a deliberate breaking change.

## 9 · Decide whether to continue
Research — A, C, S, AA, I

- [ ] C70 **P0** Start with 12 paired tasks across creation, maintenance, verification and concurrency. Use two models and three fresh runs per task per configuration. This is a pilot.
- [ ] C71 **P0** Record all attempts including failures, tool output, retries, documentation, wall time and total inference cost. Divide total spend by independently accepted changes. Report zero successes explicitly.
- [ ] C72 **P0** Measure clean and incremental builds, proof time, CPU throughput, peak memory, bytes per suspended task, service throughput, p50 and p99 latency and cancellation cleanup time.
- [ ] C73 **P0** Match hardware, worker limits, input sizes, overflow behaviour, optimization settings and I/O dependencies. Compare equal offered load and report errors and rejected requests.
- [ ] C74 **P1** Repeat on held-out repository tasks. Report paired differences and uncertainty by task. Keep workloads separate so an average cannot hide a regression.
- [ ] C75 **P1** Predeclare a decision rule. Suggested starting target is lower cost per accepted change at equal or higher correctness than enhanced Rust, with CPU throughput at least 90% of Rust and service p99 at most 110% of Rust at matched load. Treat inconclusive results as inconclusive.

### P2 · Invest only when a measured problem justifies it

- [ ] C76 Build a custom scheduler only if profiling attributes a missed target to scheduling and a prototype closes the gap.
- [ ] C77 Add direct LLVM or a second debug backend only if the first route misses a documented runtime or feedback target. Require differential tests across both paths.
- [ ] C78 Add automated parallelization only for operations with proven independence and a measured speedup. Preserve error ordering and resource limits.
- [ ] C79 Expand proof coverage to the compiler or runtime only after defining a stable core and a reviewable trust boundary.
- [ ] C80 Add Windows and ARM64 after running the same concurrency, ABI and arithmetic conformance suite on each target.

## Reading map

This is a targeted review of papers, preprints and project documentation. The checks above are proposed applications of the research. No paper establishes that APL will outperform Rust. Newer preprints should be treated as provisional evidence.

- **A** · Agent interface design — [SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering](https://arxiv.org/abs/2405.15793)
- **B** · Type-directed generation — [Type-Constrained Code Generation with Language Models](https://arxiv.org/abs/2504.09246)
- **C** · Stronger correctness tests — [Is Your Code Generated by ChatGPT Really Correct? Rigorous Evaluation of Large Language Models for Code Generation](https://arxiv.org/abs/2305.01210)
- **S** · Agent token costs — [The Best Programming Language for Tokenmaxxing: An Investigation of Coding Agent Behavior Across Programming Languages](https://arxiv.org/abs/2607.22807)
- **AA** · Unfamiliar languages — [No Resource, No Benchmarks, No Problem? Evaluating and Improving LLMs for Code Generation in No-Resource Languages](https://arxiv.org/abs/2606.16827)
- **D** · Trusted abstractions — [RustBelt: securing the foundations of the rust programming language](https://people.mpi-sws.org/~dreyer/papers/rustbelt/paper.pdf)
- **E** · Ownership model — [Oxide: The Essence of Rust](https://arxiv.org/abs/1903.00982)
- **F** · Effect types — [Koka: Programming with Row Polymorphic Effect Types](https://arxiv.org/abs/1406.2061)
- **J** · Functional verification — [Dafny: An Automatic Program Verifier for Functional Correctness](https://www.microsoft.com/en-us/research/publication/dafny-automatic-program-verifier-functional-correctness-2/)
- **T** · Verifier-guided repair — [AxDafny: Agentic Verified Code Generation in Dafny](https://arxiv.org/abs/2606.32007)
- **X** · Specification faithfulness — [Are LLM-Generated Formal Specifications Faithful to Their Requirements? A Study on Bimodal Formal Specification Generation](https://arxiv.org/abs/2610.32053)
- **N** · CPU task parallelism — [The Design of a Task Parallel Library](https://www.microsoft.com/en-us/research/publication/the-design-of-a-task-parallel-library/)
- **H** · Work stealing for structured tasks — [Scheduling Multithreaded Computations by Work Stealing](https://www.cs.cornell.edu/courses/cs612/2006sp/papers/blumofe94.pdf)
- **Q** · Cancellation failures — [Cancellation in Systems: An Empirical Study of Task Cancellation Patterns and Failures](https://www.usenix.org/conference/osdi22/presentation/sethi)
- **Y** · Queueing and overload — [SEDA: An Architecture for Well-Conditioned, Scalable Internet Services](https://www.cs.cmu.edu/afs/cs/academic/class/15712-f08/www/readings/Welsh01.pdf)
- **I** · Systematic scheduling tests — [CHESS: A systematic testing tool for concurrent software](https://www.microsoft.com/en-us/research/publication/chess-a-systematic-testing-tool-for-concurrent-software/)
- **U** · Concurrency bugs beyond data races — [Fearless Concurrency? Understanding Concurrent Programming Safety in Real-World Rust Software](https://arxiv.org/abs/1902.01906)
- **K** · Bounded validation — [Alive2: Bounded Translation Validation for LLVM](https://users.cs.utah.edu/~regehr/alive2-pldi21.pdf)
- **L** · Compiler differential testing — [Finding and Understanding Bugs in C Compilers : Flux Research Group](https://www.flux.utah.edu/paper/yang-pldi11)
- **Z** · X10 documentation on async and finish — [The X10 Performance Model](https://x10-lang.org/documentation/intro/latest/html/node5.html)
- **R** · Rattle project documentation — [rattle/rattle/README.md at main · anthropics/rattle · GitHub](https://github.com/anthropics/rattle/blob/main/rattle/README.md)

