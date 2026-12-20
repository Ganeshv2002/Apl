# Native verification

Build with `rustc --edition=2021 -O compiler/aplc.rs -o build/aplc` and the
same Z3 library as check. The following commands operate on single APL
sources. They never publish to the session or on-disk proof cache.

```sh
build/aplc spec examples/impact/payroll.apl cap
build/aplc goals examples/impact/payroll.apl
build/aplc modular examples/functions.apl
build/aplc preserve original.apl edited.apl
build/aplc equivalent original.apl edited.apl
```

- **spec** shows the signature, declared clauses, inferred effects and
  authored context for one or all functions. It runs analysis only. A spec
  can be exported separately from the implementation and reviewed as data.
- **goals** enumerates the lowered assumptions, range checks, divisors,
  callee preconditions and postconditions. IDs are ordinal within a function
  for this revision. Only a successful whole run proves the program. On
  proof failure stderr contains the obligations encountered through the
  failing function and the original diagnostic, including any witness.
  Analysis errors use the standard diagnostic.
- **modular** tries a proof with independent fresh i64 results constrained
  by the postconditions of already proved, binding-free helpers whose
  contracts have no nested calls or folds. It proves preconditions at
  each call. Facts are guarded by branch reachability. If every direct
  callee is eligible, the caller may discharge its obligations this way.
  Weak summaries or inconclusive abstract attempts fall back to exact
  bodies. Only exact failures are reported to the user. The entry also
  receives the ordinary check to validate concrete defaults. Exact DAGs
  are retained for fallback. This command does not remove expansion
  limits or claim faster builds. Regular check and build stay exact.
- **preserve** is a deliberately strict return-only gate. Both sources must
  prove. It freezes all bytes outside return spans including contracts,
  defaults and signatures, rejects added effects, and checks equivalence of
  helpers used by bindings and clauses. E037 signals a structural mismatch.
  A changed output inside a weak contract can still pass.
- **equivalent** adds per-function result equality and checks preconditions
  in both directions over the same inputs. A difference fails with a
  witness when available. Timeouts and expansion errors fail closed.

Authored requirements are untrusted text. The proof assumes the frontend,
IR lowering, Z3 and compiler runtime are correct. Neither an empty list of
open goals nor an unchanged specification establishes customer intent.

### Timing

[Fresh-process samples](../benchmarks/verification/verification.json) use
examples/functions.apl on Linux with rustc 1.85.1 -O and Z3 4.13.3.
Run `python benchmarks/verification/run.py build/before build/aplc` with
the first binary built at 444b338. In nine alternating trials after a
warmup, median check took 25.131 ms before and 23.353 ms after. Modular
took 29.942 ms and goals 28.739 ms. The small workload includes a fallback.
Timings on a shared host do not establish a speedup.

## Mutation testing

```sh
build/aplc audit examples/functions.apl savings
build/aplc mutate examples/functions.apl
build/aplc mutation-gate examples/invoice.apl due
```

All three commands first verify the original and never write edits.
Audit provides simple result substitutions and proposes up to three
stronger clauses that prove on the original and reject one or more
survivors. Exact restatements carry a caution. The existing Python audit
command forwards to this compiler command. Mutation testing additionally
changes arithmetic, min/max, boundary values, comparison strictness and
equality inside the selected return expression. Omitting the symbol tests
all functions. Each probe changes one expression and rechecks the function
and its transitive callers, including their invariants.

- **rejected** means a safety or contract check failed, possibly in a caller.
  The diagnostic refers to the mutated source. The legacy audit also counts
  E033 type errors as rejections. Extended testing treats these as unknown.
- **equivalent** means equality was established for the selected function
  on its valid inputs. This includes identical substitutions.
- **survived** means the mutant verified and the solver or concrete evaluator
  witnessed a different result. Review the witness against intended behaviour.
- **unknown** includes unsupported mutations and inconclusive proofs.

The score divides rejections by rejections plus survivors and is null for
an empty denominator. Inspect the counts alongside the score. The gate
exits 1 with JSON on stderr for survivors, unknowns, empty probe sets or
incomplete coverage (64 probes per symbol and 512 per run). Mutate and
audit return findings on stdout. A passing gate covers only these probes.
It cannot guarantee completeness of the specification or replace
independently authored tests. No files or test commands supplied by an
agent are executed by these operations.

### Audit measurements

On the same host, [seven paired trials](../benchmarks/verification/mutations.json)
of the savings audit took a median 541.158 ms using the original Python
orchestrator and 129.665 ms using native audit. Both responses used 128
o200k_base tokens including the trailing newline. The
[first native version](../benchmarks/verification/verbose.json) used 145.
The harness checks agreement on probes, statuses and suggestions. The
extended tests found five survivors for savings and none for invoice.due.
These are local process times and response tokens. They do not measure an
agent's total generation or acceptance cost.

Run with tiktoken 0.14.0 and the old script and compiler from 444b338.

```sh
python3 benchmarks/verification/mutations.py build/old-agent.py build/before build/aplc
```

## Additional verification gates

```sh
build/aplc bounds examples/domains/contribution.apl BasisPoints 0 10000
build/aplc smt examples/batch.apl
build/aplc double-check examples/batch.apl
```

**bounds** verifies one existing nominal domain against an inclusive i64
interval. The checker proves that declared preconditions imply the bounds
on each typed parameter. It checks casts and intermediate arithmetic where
they execute, even inside clauses. Reads, branch results and calls inherit
the checks at their origins. Bindings are evaluated before requires, so a
cast in an early binding cannot rely on a later clause. Bounds on Cents of
0 through 100000000 fail on the intermediate product in this example.
E039 covers invalid bounds and unused or missing domains. This command
is an explicit policy check. Ordinary builds have no implicit interval.

**smt** runs the exact proof and emits JSON containing the SMT-LIB sessions
and ordered expected answers, including feasibility and fold induction.
Concrete-only evaluation creates no SMT queries. **double-check** replays
the same sessions with cvc5 in incremental mode with internal proof checking
and a ten-second limit per session. Install a trusted cvc5 on PATH for
this optional command. A missing executable, disagreement, unknown answer,
timeout, extra output or empty set of queries fails closed with E038.
Original proof errors remain authoritative. Both solvers share the APL
frontend and its encoding. This does not check the encoding itself or
certify the generated machine code.

[Replay measurements](../benchmarks/verification/replay.json) cover 62
queries across five programs with cvc5 1.1.2. On contribution, seven
paired trials gave 19.573 ms before (41926e0), 20.289 ms for exact check,
21.263 ms for bounds and 49.736 ms for double-check. Corresponding output
sizes were 11, 11, 23 and 24 o200k_base tokens. Reproduce with
`python3 benchmarks/verification/replay.py build/v2 build/aplc`.

## Independent examples

```sh
build/aplc test examples/functions.apl savings examples/verification/savings.cases
build/aplc mutation-gate examples/functions.apl savings examples/verification/savings.cases
build/aplc test-binary examples/functions.apl examples/verification/payroll.cases
```

A case is a space-separated list of signed i64s followed by `=>` and one
expected i64. Use declaration order, flattened fields for records and
input order for main. A zero-argument example looks like `=> 42`. Blank
lines and # comments are ignored. Supply 1 to 256 examples. The compiler
proves the entire source before checking results. E040 reports invalid
examples, out-of-contract inputs or disagreement with the original.

**test** evaluates a named function on the proof DAG. **mutate** and
**mutation-gate** accept the same cases after a symbol. Each mutant is
first checked against the formal guarantees. A verified mutant that fails
an independent example counts as rejected and reports the first failing
case line. The `killed_by_test` count is included in `rejected`. Remaining
mutants still undergo equivalence checking. Keep expected values under
independent review. An automatically copied implementation may repeat
the original mistake.

**test-binary** checks main against the proof DAG, compiles the proved
source with the normal Rust backend in a private scratch directory, then
runs the fresh executable once per case. Any unexpected exit status,
stderr or output mismatch fails with E041. Use trusted build tools.
Passing these examples gives finite evidence about code generation.

[Example measurements](../benchmarks/verification/cases.json) use seven
paired trials after warmup. The harness writes a fixed savings edit and
checks six independently supplied main results. Median time was 361.875 ms
for the prior verified build plus six launches versus 369.927 ms for
test-binary. Command responses were 42 versus 17 o200k_base tokens.
The prior build response contains a temporary path. The harness consumes
the executable outputs internally. On unedited savings the previous and
current mutation checks took 71.531 and 70.497 ms (269 tokens each).
Adding four examples caught all five otherwise surviving changes and
took 54.826 ms (262 tokens), avoiding five equivalence checks. This tiny
workload cannot predict performance on general software projects.
Reproduce with `python3 benchmarks/verification/cases.py build/v3 build/aplc`
where v3 is 469ad3b.

## Type-aware probes and compact reports

```sh
build/aplc mutation-summary examples/domains/contribution.apl
build/aplc mutate examples/domains/contribution.apl contribution
build/aplc mutation-gate examples/domains/contribution.apl main examples/verification/contribution.cases
build/aplc test-binary examples/domains/contribution.apl examples/verification/contribution.cases
```

Extended mutation commands reuse the compiler's nominal types. A replacement
with a different numeric unit uses an explicit conversion such as
`Cents(Int(rate))`. This simulates using a rate as a payment. Incompatible
error tags cannot legally be cast, so the generator uses variants of the
declared result type. Any generated probe that still fails type checking
is unknown and prevents a passing gate. Audit retains its existing probes.

**mutation-summary** accepts the same arguments as **mutate**. It runs
every probe and reports the same gate, totals, score and truncation flags.
For each symbol it shows at most the first survivor and first unknown.
Inspect the JSON gate or run **mutation-gate** for a failing exit status.
Use **mutate** for full diagnostics.

In the contribution example all eight helper mutations fail verification.
Four main mutations satisfy its weaker clauses. The five independent
examples reject all four and pass on the compiled binary. The whole-file
run without those examples continues to report a weak main contract.

[Seven paired trials per query](../benchmarks/verification/typed.json)
after warmup compared 755ef01 with both current modes. Across the five
queries, summed median o200k_base response sizes were 4,086 tokens before,
4,080 with full reports and 516 with summaries. Summed median elapsed
times were 271.035, 289.067 and 290.211 ms respectively. The two current
modes agreed on gate decisions and counts. The 87.4% token saving compares
the current modes and only measures CLI output. These queries include both
a single helper and its whole program. Reproduce with tiktoken 0.14.0 and
`python3 benchmarks/verification/typed.py build/v4 build/aplc`.

## Can the specification determine the answer?

```sh
build/aplc mutation-summary examples/verification/ambiguous.apl fee
build/aplc unique examples/verification/ambiguous.apl fee
build/aplc unique examples/invoice.apl due
```

The fee returns 41 and its clauses permit 41 or 43. Constants zero and
one and the neighboring values 40 and 42 all fail. This passes the finite
mutation gate. The second command exits 1 with E042, reporting 41 and 43
for the same inputs. The invoice rule uniquely determines its result.

The compiler first verifies the complete original program. For the chosen
function it binds a fresh i64 to the postconditions at the same inputs,
restricts error results to valid tag ordinals and asks whether a different
result is possible. Every reported ambiguity is checked again by evaluating
the original proof DAG twice, once with the proposed result substituted in
the clauses. The JSON includes the input values and both results. The
symbolic approximation can include undefined arithmetic or invalid nested
calls for an alternate result. Failed replay, solver timeout or budget
exhaustion is inconclusive and exits nonzero. No proof cache is updated.

A unique result is relative to the declared input domain, current local
bindings and helper definitions. An exact restatement of a wrong rule can
be unique. Keep independent business examples. This opt-in check does
not impose exact specifications on functions that intentionally allow
multiple outputs.

[Seven timed trials](../benchmarks/verification/unique.json) after warmup
on the same local Linux setup gave median uniqueness checks of 9.94 ms
for the fee, 26.87 ms for savings and 26.35 ms for invoice.due. Output
was 27, 30 and 9 o200k_base tokens. Results include ordinary verification.
Run `python3 benchmarks/verification/unique.py build/preunique build/aplc`
with the prior binary built at 1ed80b5. The checks answer different
questions, so a time difference between them is not an optimization claim.
