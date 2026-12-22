# Using APL

> **Agents:** read the [agent quickstart](agent-quickstart.md) instead, or run `build/aplc help`. It is about 600 tokens and covers what an edit needs. `build/aplc help TOPIC` prints one section of this guide.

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

Search returns repository anchors. Check unresolved entries against source. Native context returns code, source lines and direct calls for multi-function files. Add a [context block](../examples/safe_payroll.apl) before a function with a quoted intent. Optional fields include req, functionality, architecture and business. Treat these as descriptions. Encode enforceable rules in contracts. Inspect returns the parsed tree. Rename prints a single-function preview without modifying the file.

Keep a session open and send one command per line. After an edit, check the JSON status, verified and reused arrays. Use clean to force a full proof or `build build/demo` to verify and compile. Cache lifetime is one process. Code generation still covers the whole file.

## Diagnose failures

| Code | Next step |
|---|---|
| E005 | Check binding scope and declaration order. |
| E007 / E008 | Fix division by zero or overflow at the default values. |
| E011 / E012 | The `violated` field names the clause (for a call, `helper: requires ...`). Reproduce the counterexample, then guard, clamp or adjust the contract. |
| E017 | The message says `Possible division by zero` or `Possible signed 64-bit overflow`. Guard the divisor or use `div_or`, and bound intermediate arithmetic for the whole input range. See [safe payroll](../examples/safe_payroll.apl). |
| E018 / E020 | Simplify an inconclusive proof or fix contradictory requirements. |
| E021 / E022 | Check helper declaration order and argument count. |

Proof errors also carry a one-line `hint`. A successful `build` prints `{"status":"proved","symbolic_inputs":N,"scope":...}`, so no separate check is needed. One-shot native errors go to stderr. Sessions return JSON errors on stdout. Python run tests concrete values only. Both check commands verify declared integer properties. Neither validates the completeness of the business rules. Use emit-rust only for inspection because it bypasses verification.

## Reproduce checks

Run `python3 -m unittest discover -s tests -v`. Check the skip count and ensure rustc is on PATH. See [timing methodology](../benchmarks/README.md) and [incremental verification](../benchmarks/incremental.md).

## Branches, records and lists

An `if` expression compares integers and yields one integer. Both branches are required. Only the chosen branch executes. The [ratio example](../examples/ratio.apl) proves the helper's nonzero requirement specifically on the else path.

```rust
return if units == 0 { 0 } else { ratio(units) }
```

Use a record to group related values. Declare it before all functions. Supply fields once in declaration order and pass the whole binding by name. Read fields with a dot. Every field is an immutable Int. Two records with different names are distinct even with identical fields.

```rust
record Invoice { subtotal: Int, credit: Int }

fn due(bill: Invoice) -> Int {
    requires bill.subtotal >= 0
    requires bill.credit >= 0
    return if bill.credit >= bill.subtotal { 0 } else { bill.subtotal - bill.credit }
}

fn main() -> Int {
    let order = Invoice { subtotal: 1200, credit: 300 }
    return due(order)
}
```

The [full invoice example](../examples/invoice.apl) includes postconditions, agent context and runtime inputs. With no arguments it prints 900. Supply every input in declaration order to override the defaults at runtime. The following runs print 175 and 0.

```sh
build/aplc build examples/invoice.apl -o build/invoice && build/invoice 200 25
python3 apl.py run examples/invoice.apl --args 100 150
```

Runtime checks still apply. E029 means invalid integer syntax, range or argument count on a program with inputs. E011 means the values violate a requirement. Programs without input declarations do not read native arguments.

For a [bounded reduction](../examples/batch.apl), declare a list with `let amounts = [10, 20, last]`. Access the first element with `amounts[0]` or the size with `len(amounts)`. Write `fold(amounts, 0, add)` to start at zero and call add(accumulator, item) from left to right. The compiler expands each call and checks every precondition. The reducer must be an earlier helper with two Int parameters. Lists hold 1–64 integers and require literal indexes. List and record construction belong in ordinary let bindings outside concurrent groups.

E027 identifies a bad record declaration or type, E028 a field or record argument mismatch, E030 an invalid list or index. Native context includes record layouts. Inspect shows the expanded scalar bindings and reducer calls. Rename is restricted to single-function files with scalar bindings.

## Current scope

The language handles small integer rules and bounded batches. Helpers return Int. Record parameters and locals compile into separate integer values. An operation such as due has one named definition and direct callers. There is no implicit receiver, inheritance, dynamic dispatch, nested record, mutable object or heap identity.

General applications still need text and Boolean values, package distribution, dynamic collections, general iteration, error payloads, file and network I/O, and a package ecosystem. The verified subset has no arbitrary loops or recursion. Use a host language for those parts today.

### Bounded contracts

Write `requires 0 <= rate <= 10000` or `ensures 0 <= result < cap`.
Each expands into two independently checked clauses in source order.
The middle must resolve to an immutable read. Bind a calculation first if it
is safe before the preconditions. Only ascending pairs are supported.
In an `if` condition write `0 <= rate && rate <= 10000`.

## Compact grammar

Here brackets mean optional syntax, braces mean repetition, and quotes mark literal tokens. Identifiers use ASCII letters, digits and underscores and cannot start with a digit. Int literals contain at most 19 decimal digits and must fit in a signed 64-bit integer. Context strings occupy one line and have no escape syntax.

```ebnf
file       = { "domain", name }, { errorType }, { record }, { helper }, main ;
errorType  = "error", name, "{", name, ",", name, { ",", name }, "}" ;
record     = "record", name, "{", field, { ",", field }, "}" ;
field      = name, ":", "Int" ;
helper     = [ context ], "fn", name, "(", [ param, { ",", param } ], ")", body ;
param      = name, ":", ("Int" | domainName | recordName) ;
main       = [ context ], "fn", "main", "(", ")", body ;
context    = "context", "{", entry, { entry }, "}" ;
entry      = ("functionality" | "architecture" | "intent" | "business" | "req"), string ;
effects    = "effects", "{", [ name, { ",", name } ], "}" ;
body       = "->", ("Int" | domainName | errorName), [ effects ], "{", { binding }, { "requires", clauses },
             { "ensures", clauses }, "return", expr, "}" ;
clauses    = clause, { "&&", clause } ;
clause     = comparison | expr, ("<" | "<="), read, ("<" | "<="), expr ;
read       = name | name, ".", name | name, "[", index, "]" | "(", read, ")" ;
binding    = "input", name, "=", number | "let", name, "=", (expr | object | list)
           | "concurrent", "{", task, task, { task }, "}" ;
task       = "let", name, "=", expr ;
object     = recordName, "{", pair, { ",", pair }, "}" ;
pair       = name, ":", expr ;
list       = "[", expr, { ",", expr }, "]" ;
comparison = expr, ("==" | "!=" | "<" | "<=" | ">" | ">="), expr ;
condition  = conjunction, { "||", conjunction } ;
conjunction = comparison, { "&&", comparison } ;
expr       = product, { ("+" | "-"), product } ;
product    = atom, { ("*" | "/"), atom } ;
atom       = number | name | name, ".", name | name, "[", index, "]" | "(", expr, ")"
           | "I64_MIN" | "I64_MAX"
           | ("Int" | domainName), "(", expr, ")"
           | ("min" | "max"), "(", expr, ",", expr, ")" | "len", "(", name, ")"
           | "checked_div", "(", expr, ",", expr, ")", arms
           | "match", errorName, "(", name, ")", arms
           | "div_or", "(", expr, ",", expr, ",", expr, ")"
           | "fold", "(", name, ",", expr, ",", name, ")"
           | name, "(", [ argument, { ",", argument } ], ")"
           | "if", condition, "{", expr, "}", "else", "{", expr, "}" ;
arms       = "{", name, "->", expr, { ",", name, "->", expr }, [ "," ], "}" ;
argument   = expr | recordBinding ;
```

`&&` and `||` short-circuit and lower to nested `if` branches, so only the evaluated comparisons are checked. A `&&` in `requires` or `ensures` is the same as separate clauses. `||` is rejected there with E010. `div_or(n, d, f)` is `f` when `d == 0` or for `I64_MIN / -1`, otherwise `n / d`. There is no unary minus. Write `0 - 3`.

Use unique context keys. Only main accepts input declarations. Each index is an unsigned decimal literal below the list length. The preceding sections specify scope, type, size and proof rules. Use the compiler to validate these additional constraints.

## Compiler entry points

The Python CLI uses the same native parser and semantic checks as aplc. It builds a private temporary driver once per process by default. For repeated calls, build the compiler as shown above and run `export APL_COMPILER="$PWD/build/aplc"` in your shell. Point this only at a trusted executable built from the same checkout. Rebuild after compiler edits or unset the variable to return to temporary builds.

| Command | Result |
|---|---|
| `build/aplc ir examples/invoice.apl` | Typed representation in JSON |
| `build/aplc deps examples/functions.apl savings` | Signature, rules, calls, affected functions, captures and effects |
| `build/aplc invariants examples/batch.apl` | Checked fold summaries and decreasing measures |
| `build/aplc rename examples/payroll.apl cap ceiling` | Scalar rename preview on stdout |

See the [compiler guide](compiler-foundation.md) for schemas, proof limits and the ownership design.

### Persistent proof reuse

Run `build/aplc cached examples/functions.apl` twice. The second process reports reused functions. On Linux this opt-in mode keeps the last successful token snapshot per canonical path under ~/.apl-verified-v1. It rechecks changed declarations and transitive callers, even across restarts. The store is private to the user and may contain source tokens. Use only with a trusted account and HOME. A checksum detects accidental corruption. Anyone who controls the account can forge its cache. Clean check and build never trust it.

The cache generation uses Linux file identities including change time for the driver and mapped Z3 library. This mode requires /proc and /usr/bin/sha256sum. Rebuilding the compiler invalidates prior entries. Each process still parses, resolves and lowers the source. Cache I/O may outweigh savings on small programs.

### Arithmetic edits

APL checks signed i64 arithmetic. Bindings precede requires, then return,
then ensures on result. Prove each callee's requires. Helper bodies are visible.
Use min(a,b), max(a,b), or if x < y { x } else { y }. Only the chosen arm runs.
Division truncates toward zero. div_or(a,b,f) returns f on zero divisor or
I64_MIN / (0 - 1). Write 0 - x for negation. In contracts, 0 <= x < n
checks both bounds. fold(xs,init,fnName) reduces left to right.

### Compact agent context

Run `python3 tools/agent.py context examples/functions.apl capped` from the repository root. It extracts the exact return expression, signature, contracts, effects and impact from a single compiler snapshot. The revision covers the entire file including comments. Authored metadata stays separate from derived facts. No proof is implied. Output defaults to 2,048 UTF-8 bytes. Increase --bytes for larger functions. Pass --compiler PATH before the command for a different native driver.

For several known symbols, run `aplc bundle examples/functions.apl savings,capped`.
The response has one revision and a functions array in request order.
Each entry is an exact impl card with its revision moved to the envelope.
For modules the shared field is project_revision. Supply an optional final
byte limit (default 16384, including newline). Empty, duplicate or unknown
names and oversized responses fail without partial output. In a session
send `bundle savings,capped`. For one symbol use `card FILE NAME impl`.
For tiny self-contained files the source alone may be smaller. A host
that sends raw source must still track the revision and validate edits.
Use `aplc help arithmetic` for a short reminder on integer expression edits.

### Transactional edits on Linux

One patch can replace whole functions, return expressions and add contract clauses. Add `"revision"` (from `tools/agent.py context`) to reject the patch if the file changed since you read it. Leave it out for a single-agent edit.

```sh
cp examples/functions.apl build/demo.apl
cat > build/edit.json <<'JSON'
{"returns": {"savings": "pay / 25", "premium": "pay / 200"},
 "ensures": {"savings": ["result <= pay"]}}
JSON
python3 tools/agent.py edit build/demo.apl build/edit.json          # verified preview
python3 tools/agent.py edit build/demo.apl build/edit.json --apply  # verified write
```

| Key | Value | Effect |
|---|---|---|
| `functions` | `{"name": "fn name(...) -> Int { ... }"}` | Replace the whole declaration. It must still declare `name`. |
| `returns` | `{"name": "expression"}` | Replace only the return expression. |
| `requires` / `ensures` | `{"name": ["clause", ...]}` | Insert clauses in grammar order, keeping the function's indentation. |

Steps apply in the table's order. The whole candidate must pass a clean check, or the original stays intact and the compiler's JSON diagnostic is printed. An advisory directory lock coordinates tool writers, and an atomic rename preserves basic permission bits. External editors that ignore the lock can race the final check, so use a dedicated worktree. Verification covers stated contracts only.

### Weak-contract audit

See [native verification](native-verification.md) for proof goals, modular checks, edit gates, and the native `aplc audit`, `aplc mutate` and `aplc mutation-gate` commands.

Run `python3 tools/agent.py audit examples/functions.apl savings`. The tool checks the original, then tries zero, one, parameters and scalar locals as replacement results. A weak finding requires a verified alternative and a counterexample to equality with the original. The audit never edits the file. No-witness only means these probes did not expose a difference. A caller constraint can reject a mutant that a helper alone would permit. Unsupported or inconclusive checks remain unknown. Review the verdict in JSON, since a completed audit exits successfully even for weak contracts. A weak verdict includes up to three `suggestions`: `ensures` clauses that the current code proves and that reject the surviving alternatives, with the alternatives each one rejects. `actionable` is false when none were found. A suggestion that restates the implementation carries a caution. Pair it with an independent test.

## Nominal integer domains

The [contribution example](../examples/domains/contribution.apl) distinguishes Cents from BasisPoints. Declare each with `domain Name` at the top of a file before records and functions. Construct a value explicitly with `Cents(500)`. Use `Int(rate)` to expose a raw integer at a deliberate conversion boundary.

```sh
build/aplc check examples/domains/contribution.apl
build/aplc build examples/domains/contribution.apl -o build/contribution
build/contribution 50000 1250
```

The result is 6,250 cents. Both amounts and basis points use checked signed 64-bit storage. A call passing a rate in the salary position fails with E033. Invalid or duplicate domain declarations use E034.

- Helper parameters, results, locals, comparisons, addition, subtraction, minimum and conditional branches respect exact nominal types.
- Scale a domain by an Int on either side of multiplication, or divide a domain by an Int. Operations combining unlike units require a deliberate conversion. Rewrapping a raw Int does not change scale or perform currency conversion.
- CLI inputs, record fields, list items and folds remain Int. Construct domain values at the boundary. No decimal arithmetic, universal range constraints or automatic unit conversions are implied. Use contracts to state allowable ranges and rounding.
- The native checker validates units before proof and code generation. Both engines then calculate on integers. The full IR retains conversion nodes and signatures. The Python interpreter erases conversions after checking.


## Project workflow

Run `python3 tools/workflow.py check FILE` for project imports, proof, build and local examples.
See [agent workflow](agent-workflow.md) for requirement lookup, effects, typed errors,
execution budgets, idempotency keys and task replay. E035 indicates an effect violation.
E036 identifies invalid error handling. Only helpers can return error types.
