# APL · Artificial Intelligence Programming Language

**APL** (pronounced *Apple*) is an experimental programming language for AI coding agents. It combines checked integer arithmetic, runtime contracts and structured tools for inspecting and editing code. Its native compiler translates APL to Rust and builds an executable with `rustc`.

```rust
fn main() -> Int {
    let pay = 10005
    let rate = 500
    let cap = 400

    requires pay >= 0
    requires rate >= 0
    requires rate <= 10000
    requires cap >= 0
    ensures result >= 0
    ensures result <= cap

    return min(pay * rate / 10000, cap)
}
```

The [payroll example](examples/payroll.apl) computes a contribution of 500 cents and applies a 400-cent cap. Both the interpreter and the native executable print `400`.

[Build the compiler](#apl-03-native-compiler) · [Run benchmarks](benchmarks/README.md) · [Read the plan](docs/PLAN.md)

This project is independent of the established APL array language.

## Try the prototype

From the project root, use Python 3.10+ with no additional packages.

```sh
python3 apl.py check examples/hello.apl
python3 apl.py run examples/hello.apl
python3 apl.py run examples/payroll.apl
python3 -m unittest discover -s tests -v
```

Expect a JSON success response, then 42 and 400. On Windows use `py -3` in place of `python3`.

### Optional native build on Linux with Rust installed

```sh
mkdir -p build
python3 apl.py emit-rust examples/payroll.apl > build/payroll.rs
rustc -O build/payroll.rs -o build/payroll
./build/payroll
```

## What works today

A single integer-returning main function supports immutable bindings, decimal literals of up to 19 digits, parentheses, binary arithmetic, min and line comments. Multiplication and division bind tighter than addition and subtraction. Division truncates toward zero. Intermediate results use checked signed 64-bit arithmetic. The payroll example is a synthetic arithmetic fixture.

The Python front end parses APL and checks binding names. The interpreter evaluates the program. The experimental compiler emits Rust source. The check command does not execute arithmetic or prove contracts. Front-end errors use JSON on stderr. Generated binaries currently panic on arithmetic errors.

## Roadmap

See the [80-item research checklist](docs/checklist.md). The next milestone is typed functions with parameters, calls and source diagnostics. Then add scoped tasks, cancellation and bounded parallelism for the payroll preview. Ownership checking and formal proof support are future work. The [current benchmarks](benchmarks/README.md) cover a small payroll calculation.

## Agent workflow

Use `python3 tools/plan.py` for one task, `python3 tools/plan.py status` for ready work, or pass an ID such as `B01` to inspect dependencies. See [the execution plan](docs/PLAN.md) for sequencing, experiments and release criteria. The [task register](plan/tasks.tsv) maps all 80 research checks to work packages.

## Hybrid APL 0.2

The [payroll example](examples/payroll.apl) demonstrates the five adopted design principles. Free text in `// intent` is untrusted metadata. The compiler never interprets it as code. Fixed English keywords specify checks. Arithmetic uses familiar operators. Integer contracts run in both engines. Structured tools inspect and rename bindings.

```sh
python3 apl.py inspect examples/payroll.apl
python3 apl.py rename examples/payroll.apl --from cap --to limit
```

Inspect returns a JSON tree with a source digest. Rename prints a reparsed preview and leaves the input unchanged. Only one flat binding scope is supported. The names `requires`, `ensures` and `result` are now reserved.

Execution order is bindings, then all `requires` checks (E011), then the return expression, then all `ensures` checks (E012) with `result` bound. Each clause compares two integers with one of `== != < <= > >=`. The first failed clause stops execution. Put arithmetic that depends on preconditions in the return expression. The check command validates grammar and names only. A passing run establishes the checked properties for that input alone.

## APL 0.3 native compiler

Build the compiler once with a recent stable Rust toolchain. No Python process is needed for subsequent native builds.

```sh
mkdir -p build
rustc --edition=2021 -O compiler/aplc.rs -o build/aplc
build/aplc build examples/payroll.apl -o build/payroll
./build/payroll
```

Use `build/aplc emit-rust examples/payroll.apl` to inspect the generated code. The compiler still needs rustc on PATH. The Python tool remains the interpreter and agent interface. Both emitters fold adjacent inclusive lower and upper literal checks of the same immutable binding into a range test. Other checks keep their evaluation order. See [benchmark results](benchmarks/README.md).

## Native context and project lookup

An optional `context` before main declares four nonempty single-line strings. The compiler supplies the fifth part, the actual code including its contracts. See [payroll.apl](examples/payroll.apl). No quotes inside a string or escape expansion. Metadata never executes and is untrusted. A declared policy is not evidence that the implementation enforces it.

```sh
build/aplc context examples/payroll.apl
python3 apl.py context "worker contribution" --limit 2
python3 apl.py context "compiler bounds"
```

The native command validates one file and returns metadata, starting line and complete main source. The Python CLI searches a project using lexical ranking, inline fields and optional [cross-file links](apl.context.json). It resolves anchors against live lines, marks absent or ambiguous matches as unresolved and provides a revision digest and pagination. Use --root, --offset and --bytes to control retrieval. Project lookup scans the tree on demand. Use a trusted project root. Cross-file links are curated, not an inferred call graph. See the [agent lookup pilot](benchmarks/discovery.md).

## Compile-time contracts

The optional verifier uses the system Z3 shared library (`libz3-4` on Debian). Run from the project root with rustc on PATH.

```sh
mkdir -p build
python3 apl.py verify examples/safe_payroll.apl --inputs pay rate cap --output build/verified
python3 apl.py verify examples/payroll.apl --inputs pay rate cap
```

The first command verifies the straight-line integer program before compiling the concrete fixture. The second intentionally produces a counterexample. The original benchmark can overflow before division. The safe version splits pay into quotient and remainder before multiplying. Symbolic inputs are distinct literal bindings generalized over signed 64-bit integers. Omitting --inputs checks only the fixed example. The verifier checks arithmetic traps in evaluation order, satisfiable preconditions and declared postconditions. Counterexamples, inconsistent assumptions, unsupported inputs, missing solvers and unknown results fail the gate. A failed build does not replace an older executable. Check exit status before running.

The verifier proves bounds and arithmetic safety for the safe example. A separate test compares it to an independent big-integer formula. The compiler, runtime and completeness of the business specification are outside the proof. Ordinary aplc builds still use runtime checks only.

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
