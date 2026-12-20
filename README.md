# APL · Agent Programming Language

[![APL tests](https://github.com/Ganeshv2002/Apl/actions/workflows/test.yml/badge.svg)](https://github.com/Ganeshv2002/Apl/actions/workflows/test.yml)

**Can an AI agent change a business rule without rediscovering its dependencies or silently changing who qualifies?**

APL is an experimental language and Rust compiler for AI coding agents.
It checks integer calculations, compares programs and finds examples where
a specification permits more than one answer. The research goal is to
reduce the cumulative time and tokens spent developing and maintaining
large products per independently accepted change.

[Try the demo](#try-the-demo) · [Language guide](docs/usage.md) · [Agent quickstart](docs/agent-quickstart.md) · [Proof commands](docs/native-verification.md) · [Contribute](CONTRIBUTING.md)

## A passing test can miss a policy decision

```rust
fn fee() -> Int {
    ensures result >= 41
    ensures result <= 43
    ensures result != 42
    return 41
}
```

The compiler verifies the code. All four generated mutations fail.
**Could an agent replace 41 with 43 and still satisfy every clause?**

```console
$ build/aplc unique examples/verification/ambiguous.apl fee
{"status":"ambiguous","code":"E042","symbol":"fee","inputs":{},"actual":41,"alternative":43}
```

Both answers work. The compiler replays them and gives a reviewer a
specific decision to make. Only the policy owner knows which fee is right.

## Try the demo

On Linux x86-64 with Python 3.10+, stable Rust, a linker and the Z3 shared
library (libz3-4 on Ubuntu), run this from the repository root:

```sh
python3 tools/demo.py
```

The demo builds a temporary compiler, finds the ambiguity, tightens a
temporary copy of the rule and checks that the program's output stays the
same. It runs locally without a model account. [Build and test instructions](CONTRIBUTING.md).

## What happens on the next edit?

| Question | Command |
|---|---|
| Which functions depend on this one? | `aplc deps FILE SYMBOL` |
| What did the author promise? | `aplc spec FILE SYMBOL` |
| Can two answers satisfy that promise? | `aplc unique FILE SYMBOL` |
| Did the edit change accepted inputs, defaults or results? | `aplc impact OLD NEW --brief` |
| What survived mutation testing? | `aplc mutation-summary FILE SYMBOL` |

## Evidence and limits

- [Four consecutive edits](benchmarks/maintenance) took 2.62 s with the
  earlier CLI and 0.49 s with native comparison and brief output. Response
  tokens fell from 2,743 to 982 on this synthetic workload.
- [A checkout rule in four languages](https://github.com/Ganeshv2002/Apl/tree/d24e5d4695ced6ff6cf120857040ec5036efaf7f/benchmarks/checkout)
  passed 212 checks per implementation. Python had the shortest source
  and APL had the slowest edit-to-first-output time.
- [Earlier live agent trials](benchmarks/enterprise/results.md) missed
  both efficiency targets. Local tool savings do not establish a lower
  total cost per accepted change.

APL handles bounded calculations today. Use a host application for network
I/O, storage and dynamic collections. A proof covers the written rules and
relies on the frontend, solver and Rust backend. APL (pronounced *Apple*)
is independent of the established APL array language.

## Agent tooling

[Project workflow](docs/agent-workflow.md) covers requirement lookup, local modules, effect limits,
typed errors, example replay, execution policies and whole-session token accounting.
Run `python3 tools/workflow.py check examples/workflow/modules/main.apl` after building aplc.

Agents should start with the [agent quickstart](docs/agent-quickstart.md) (about 600 tokens) or `build/aplc help`, and use `build/aplc help TOPIC` for anything else. The [guards example](examples/agent/guards.apl) shows `max`, `div_or`, `&&`/`||` conditions and the `I64_MIN`/`I64_MAX` constants. Proof errors name the violated clause and include a repair hint. `tools/agent.py edit` patches whole functions, return expressions and contract clauses in one verified transaction, and `audit` suggests stronger `ensures` clauses. `tools/impact.py` proves what a proposed patch changes before it is applied: behaviour differences with witnesses, reaching `main`, broken contracts, affected requirements and failing example cases (see [impact analysis](docs/agent-workflow.md#impact-analysis-before-an-edit)). See the [token study](benchmarks/agent/token-study.md) for the measurements behind these changes.

See the [six development checkpoints](benchmarks/agent/phases.md) for reproducible comparisons. The [usage guide](docs/usage.md#persistent-proof-reuse) covers cross-process proof reuse, symbol context, atomic edits and contract audits. The [typed contribution example](examples/domains/contribution.apl) uses distinct integer domains for cents and basis points. A05 stays on its original language snapshot.

## Try the prototype

Use Python 3.10+, a recent stable rustc, a linker and the system Z3 shared library (libz3-4 on Debian or Ubuntu). The Python CLI uses the native parser. It builds a temporary compiler once per process unless APL_COMPILER points to a trusted matching executable. Linux x86-64 is the tested target.

```sh
python3 apl.py check examples/hello.apl
python3 apl.py run examples/hello.apl
python3 apl.py run examples/payroll.apl
python3 -m unittest discover -s tests -v
```

Expect a JSON proof result, then 42 and 400. On Windows use `py -3` in place of `python3`.

### Native build on Linux with Rust and Z3 installed

```sh
mkdir -p build
rustc --edition=2021 -O compiler/aplc.rs -o build/aplc
build/aplc check examples/payroll.apl
build/aplc deps examples/functions.apl savings
build/aplc invariants examples/batch.apl
build/aplc build examples/payroll.apl -o build/payroll
./build/payroll
```

## What works today

The [invoice](examples/invoice.apl), [safe division](examples/ratio.apl) and [batch](examples/batch.apl) examples demonstrate immutable records, lazy if/else expressions, runtime inputs and fixed lists with checked folds. See [syntax and limits](docs/usage.md#branches-records-and-lists).

Integer helpers and one main function support immutable bindings, decimal literals of up to 19 digits, parentheses, binary arithmetic, min and line comments. Multiplication and division bind tighter than addition and subtraction. Division truncates toward zero. Intermediate results use checked signed 64-bit arithmetic. The payroll example is a synthetic arithmetic fixture.

One Rust front end resolves source into a typed intermediate representation. Python interprets this representation and the compiler emits Rust source. See the [compiler guide](docs/compiler-foundation.md) for dependency queries, inferred fold invariants and ownership rules. The check command validates arithmetic and declared contracts before code generation. Front-end errors use JSON on stderr. Generated binaries currently panic on arithmetic errors.

## Roadmap

Start with the [implementation plan and handoff](docs/implementation.md), [enhanced Rust comparison](docs/rust-comparison.md) and [agent context proposal](docs/context-design.md). Language extensions are proposals pending evidence.

See the [80-item research checklist](docs/checklist.md). Typed helper functions and [incremental verification](#incremental-verification) are available. The current compiler supports scoped integer tasks and integer proofs. Ownership checking, async I/O and cancellation remain future work. The [current benchmarks](benchmarks/verified.md) cover payroll, invoices, scoped builds and incremental edits.

## Agent workflow

Use `python3 tools/plan.py` for one task, `python3 tools/plan.py status` for ready work, or pass an ID such as `B01` to inspect dependencies. See [the execution plan](docs/PLAN.md) for sequencing, experiments and release criteria. The [task register](plan/tasks.tsv) maps all 80 research checks to work packages.

## Hybrid APL 0.2

The [payroll example](examples/payroll.apl) demonstrates the five adopted design principles. Free text in `// intent` is untrusted metadata. The compiler never interprets it as code. Fixed English keywords specify checks. Arithmetic uses familiar operators. Integer contracts run in both engines. Structured tools inspect and rename bindings.

```sh
python3 apl.py inspect examples/payroll.apl
python3 apl.py rename examples/payroll.apl --from cap --to limit
```

Inspect returns a JSON tree with a source digest. Rename prints a reparsed preview and leaves the input unchanged. Only one flat binding scope is supported. The names `requires`, `ensures` and `result` are now reserved.

Execution order is bindings, then all `requires` checks (E011), then the return expression, then all `ensures` checks (E012) with `result` bound. Each clause compares two integers with one of `== != < <= > >=`. The first failed clause stops execution. Put arithmetic that depends on preconditions in the return expression. Passing runtime checks covers only the executed values.

## APL 0.3 native compiler

Build the compiler once with a recent stable Rust toolchain. No Python process is needed for subsequent native builds.

```sh
mkdir -p build
rustc --edition=2021 -O compiler/aplc.rs -o build/aplc
build/aplc build examples/payroll.apl -o build/payroll
./build/payroll
```

Use `build/aplc emit-rust examples/payroll.apl` to inspect the generated code. The compiler still needs rustc on PATH. The Python tool remains the interpreter and agent interface. The native emitter folds adjacent inclusive lower and upper literal checks of the same immutable binding into a range test. Other checks keep their evaluation order. See [benchmark results](benchmarks/README.md).

## Native context and project lookup

For a single symbol, run `build/aplc card examples/functions.apl savings` or add `impl` for exact source and an edit revision. See [card formats](docs/agent-workflow.md) and [retrieval measurements](benchmarks/agent/native-context.md).

An optional `context` before each function declares four nonempty single-line strings. The compiler supplies the fifth part, the actual code including its contracts. See [payroll.apl](examples/payroll.apl). No quotes inside a string or escape expansion. Metadata never executes and is untrusted. A declared policy is not evidence that the implementation enforces it.

```sh
build/aplc context examples/payroll.apl
python3 apl.py context "worker contribution" --limit 2
python3 apl.py context "compiler bounds"
```

The native command validates one file and returns metadata, starting line and per-function source. The Python CLI searches a project using lexical ranking, inline fields and optional [cross-file links](apl.context.json). It resolves anchors against live lines, marks absent or ambiguous matches as unresolved and provides a revision digest and pagination. Use --root, --offset and --bytes to control retrieval. Project lookup scans the tree on demand. Use a trusted project root. Cross-file links are curated, not an inferred call graph. See the [agent lookup pilot](benchmarks/discovery.md).

## Compile-time contracts

Use `build/aplc check examples/safe_payroll.apl` while editing. It needs no backend invocation and never launches the target. `build/aplc build` enforces the same gate before rustc. The frontend checks fixed values directly. To verify a family of inputs, replace a literal binding such as `let pay = 10005` with `input pay = 10005`. The literal remains the executable default. Programs with inputs also accept one signed integer per input on the command line, in declaration order. The compiler checks that default and asks Z3 whether any allowed signed 64-bit value violates arithmetic safety or a postcondition.

An E017 error identifies a possible arithmetic trap with a concrete input assignment. E012 reports a failed postcondition and E018 blocks inconclusive proofs. Arithmetic in bindings runs before requires clauses and cannot rely on them. The solver timeout is three seconds per obligation. This approach checks only stated properties. A wrong implementation that always returns zero can still satisfy a weak upper bound. Keep independent tests. See [timings](benchmarks/gate.md).


The compiler uses the system Z3 shared library (`libz3-4` on Debian). Run from the project root with rustc on PATH.

```sh
mkdir -p build
python3 apl.py verify examples/safe_payroll.apl --inputs pay rate cap --output build/verified
python3 apl.py verify examples/payroll.apl --inputs pay rate cap
```

The first command verifies the straight-line integer program before compiling the concrete fixture. The second intentionally produces a counterexample. The original benchmark can overflow before division. The safe version splits pay into quotient and remainder before multiplying. Symbolic inputs are distinct literal bindings generalized over signed 64-bit integers. The Python verifier also generalizes any explicitly requested --inputs. Without input declarations or --inputs, only concrete values are checked. The verifier checks arithmetic traps in evaluation order, satisfiable preconditions and declared postconditions. Counterexamples, inconsistent assumptions, unsupported inputs, missing solvers and unknown results fail the gate. A failed build does not replace an older executable. Check exit status before running.

The verifier proves bounds and arithmetic safety for the safe example. A separate test compares it to an independent big-integer formula. The compiler, runtime and completeness of the business specification are outside the proof. Both native check and build verify by default. Runtime guards remain in generated binaries. Explicit emit-rust is a low-level inspection path without the proof gate.

## Native scoped concurrency

```rust
fn main() -> Int {
    let pay = 10000
    concurrent {
        let savings = pay / 20
        let insurance = pay / 100
    }
    ensures result == 600
    return savings + insurance
}
```

Compile [parallel.apl](examples/parallel.apl) with the native compiler. Each group starts two to eight scoped OS threads. A worker reads only immutable integers defined before the group. All handles join before results are consumed. Duplicate names, sibling dependencies and invalid group sizes fail compilation. Sequential groups are allowed. Nesting, shared mutation, cancellation and asynchronous I/O are unsupported. Arithmetic traps can panic a worker. The other workers finish before the group propagates failure. A group runs before main's preconditions, like other bindings.

The reference interpreter evaluates independent expressions serially. Z3 verifies their arithmetic and contracts, with no scheduling or thread-resource guarantees. Thread creation costs more than the tiny arithmetic in this demonstration. No concurrency speedup is claimed.

## Typed helper functions

[functions.apl](examples/functions.apl) defines two independent calculations and a cap. Declare each helper before its callers and finish with a parameterless main. Parameters accept Int, a declared domain or a record. Results can be Int or a declared domain. Recursion and forward references are rejected. Only main can introduce symbolic input defaults. The verifier checks every helper, including unused ones, for all admissible parameter values. Each caller must establish the callee's preconditions. A binding runs before its own function's requires clauses, so put calls that rely on those clauses in the return expression.

Native context reports one entry per function and its direct calls. The Python interpreter supports calls and independent clean verification. The rename preview is limited to single-function files with scalar bindings.

## Incremental verification

Start a compiler session once per source file. Keep it open while editing.

```sh
mkdir -p build
rustc --edition=2021 -O compiler/aplc.rs -o build/aplc
build/aplc session examples/functions.apl
```

Send one command per line on stdin. Read one JSON reply on stdout before sending the next command. The compiler rereads the file for each request.

| Command | Behaviour |
|---|---|
| `check` | Verify only new or edited functions and their direct and indirect callers. |
| `clean` | Discard the session cache and recheck the whole file. |
| `build build/demo` | Incrementally verify, then invoke rustc on the complete generated source. |
| `quit` | End the session without a reply. |

Try `check`, then change the savings divisor from 20 to 25, save, and send `check` again.

```json
{"status":"proved","symbolic_inputs":1,"verified":["savings","capped","main"],"reused":["premium"],"removed":[]}
```

Keys contain the exact token sequence of each declaration, including signatures, defaults, contracts and expressions. Comments, whitespace and non-executable context are excluded. Every request parses the file and resolves calls in bodies, contracts and concurrent groups. The compiler checks dependencies first. A change propagates to all callers even if the helper's contract stayed the same. Unused declarations are verified too. Removing a referenced function is an error. Proof expansion is limited to 100,000 nodes per call expansion.

The cache holds only the last successful revision in memory. Session errors include a diagnostic and leave earlier successful proofs intact unless you used clean. Inspect status before using a previously built executable. Ordinary one-shot commands, new sessions and the Python verifier start clean. Use the separate cached command to reuse proofs across restarts. The cache does not cover multiple files or incremental Rust code generation. See the [edit benchmark](benchmarks/incremental.md).
