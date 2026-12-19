# Using APL

APL compiles a single UTF-8 source file into an executable that prints one integer. Use it for small calculations with explicit safety and business rules. Start at the repository root on Linux x86-64 with Python 3.10+, recent stable Rust, a linker and the Z3 shared library. On Debian or Ubuntu install the libz3-4 and build-essential packages if missing.

## First run

```sh
mkdir -p build
rustc --edition=2021 -O compiler/aplc.rs -o build/aplc
python3 apl.py run examples/functions.apl
build/aplc check examples/functions.apl
build/aplc build examples/functions.apl -o build/demo && build/demo
```

Both runs print 500. The middle command should report proved with one symbolic input. Always check the exit status before launching a binary. A rejected edit may leave an older executable on disk.

## Write a rule

Save this as build/discount.apl.

```rust
fn discount(cents: Int) -> Int {
    requires cents >= 0
    ensures result >= 0
    ensures result <= 500
    return min(cents / 10, 500)
}

fn main() -> Int {
    input price = 1800
    requires price >= 0
    ensures result <= price
    return discount(price)
}
```

Run `build/aplc check build/discount.apl` and `python3 apl.py run build/discount.apl`. Expect a successful proof and 180. Change the cap in the return expression to 501. The default still gives 180 but checking fails with E012 for a larger price. Restore the cap before continuing.

- Define each helper before use. Finish with exactly one parameterless main. Calls are positional. No forward declarations or recursion.
- Bind immutable values with `let amount = 500`. In main, `input price = 1800` also asks the verifier to reason about every signed 64-bit price admitted by the contracts. The literal supplies the default for execution.
- Bindings execute first, followed by requires clauses in order, the return expression, then ensures clauses with result in scope. A later condition cannot protect arithmetic in an earlier binding. Callers must establish each helper's requirements.
- Use `+ - * /`, parentheses and `min(a, b)`. Division truncates toward zero. Write `0 - 3` for negative three. Comparisons are `== != < <= > >=`. Use repeated clauses for conjunction. Comments start with `//`. No semicolons.
- In a [concurrent group](../examples/parallel.apl), write two to eight let bindings. They can read earlier values, never siblings. Native code joins all scoped threads. The interpreter runs them serially. Thread startup dominates tiny calculations.

## Edit with an agent

```sh
python3 apl.py context "worker deduction"
build/aplc context examples/functions.apl
python3 apl.py inspect examples/safe_payroll.apl
python3 apl.py rename examples/payroll.apl --from cap --to limit
printf 'check\ncheck\nclean\nquit\n' | build/aplc session examples/functions.apl
```

Search returns repository anchors. Check unresolved entries against source. Native context returns code, source lines and direct calls for multi-function files. Add a [context block](../examples/safe_payroll.apl) before a function with four quoted fields, functionality, architecture, intent and business. Treat these as descriptions. Encode enforceable rules in contracts. Inspect returns the parsed tree. Rename prints a single-function preview without modifying the file.

Keep a session open and send one command per line. After an edit, check the JSON status, verified and reused arrays. Use clean to force a full proof or `build build/demo` to verify and compile. Cache lifetime is one process. Code generation still covers the whole file.

## Diagnose failures

| Code | Next step |
|---|---|
| E005 | Check binding scope and declaration order. |
| E007 / E008 | Fix division by zero or overflow at the default values. |
| E011 / E012 | Check caller requirements or a promised result. Reproduce the counterexample when provided. |
| E017 | Check intermediate arithmetic for the whole input range. See [safe payroll](../examples/safe_payroll.apl). |
| E018 / E020 | Simplify an inconclusive proof or fix contradictory requirements. |
| E021 / E022 | Check helper declaration order and argument count. |

One-shot native errors go to stderr. Sessions return JSON errors on stdout. Python run tests concrete values only. Both check commands verify declared integer properties. Neither validates the completeness of the business rules. Use emit-rust only for inspection because it bypasses verification.

## Reproduce checks

Run `python3 -m unittest discover -s tests -v`. Check the skip count and ensure rustc is on PATH. See [timing methodology](../benchmarks/README.md) and [incremental verification](../benchmarks/incremental.md).
