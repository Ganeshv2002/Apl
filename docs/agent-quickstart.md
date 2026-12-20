# APL agent quickstart

Read this instead of the full guide. For a topic, run `aplc help TOPIC` (`aplc help topics` lists them).

## Workflow
1. Read the source file. Edit it directly or with `tools/agent.py edit`.
2. `aplc check FILE`: Z3 proves arithmetic safety and every contract for **all** admissible inputs, or prints one JSON error with a counterexample and a hint.
3. Before a risky edit, `python3 tools/impact.py FILE PATCH.json` proves which functions, outputs, requirements and cases it changes, with witnesses.
4. `aplc build FILE -o OUT` runs the same proof, then prints `{"status":"proved",...,"scope":...}`. You don't need a separate check after a successful build.

## Syntax
```
fn helper(x: Int, y: Int) -> Int {
    requires x >= 0 && y >= 0      // && splits into separate clauses
    ensures result == min(x, y)
    return min(x, y)
}
fn main() -> Int {
    input a = 7                    // CLI argument 1; 7 is the default
    let b = a / 2                  // immutable binding
    requires a >= 0
    return if a > 0 && b != 0 { helper(a, b) } else { 0 }
}
```
- Order inside a function: bindings, then `requires`, then `ensures`, then `return`. `main` takes no parameters; it reads `input`s positionally from the command line.
- Operators: `+ - * /`, `min(a, b)`, `max(a, b)`, `div_or(n, d, fallback)`. In `if` conditions: `== != < <= > >=`, `&&`, `||`. `&&` binds tighter than `||`.
- Constants: `I64_MIN`, `I64_MAX`.

## Semantics
- `Int` is signed 64-bit. Every operation is overflow-checked and proved.
- `/` truncates toward zero. `div_or(n, d, f)` returns `f` when `d == 0` or for `I64_MIN / -1`, otherwise `n / d`.
- `if` is an expression, and both arms are required. Only the taken arm is evaluated and checked.
- A function's `requires` clauses are assumed inside its body. Callers must establish them.
- **Callers see the helper's body**, not just its `ensures`. A clamp inside a helper is enough to satisfy a later `requires`, so you don't need an extra `ensures`.
- Bindings run before `requires`. Put arithmetic that depends on a precondition in `return`.

## Pitfalls
- There's no unary minus: write `0 - 3`. `-3` is only valid as a CLI argument.
- `||` is not allowed in `requires`/`ensures`. Use an `if` in the expression instead.
- Integer literals have at most 19 digits. Write `I64_MIN`, not `-9223372036854775808`.
- Contracts copied from the implementation prove nothing. `tools/agent.py audit FILE FN` flags weak ones and suggests stronger clauses.

## Errors (JSON on stderr: code, line, column, message, violated, counterexample, hint)
| Code | Meaning | Usual fix |
|---|---|---|
| E011 | A call or default violates a `requires`. `violated` names the clause | Guard, clamp (`max`/`min`) or add a caller `requires` |
| E012 | An `ensures` fails for the counterexample | Fix the return expression or the clause |
| E017 | `message` says division by zero or signed overflow | `div_or`, a guard, or bounding `requires` |
| E018 | Proof inconclusive (3 s timeout) | Simplify or split the expression |
| E001/E006/E010 | Syntax: unexpected token, expected expression, expected comparison | See `aplc help grammar` |
| E021/E022 | Unknown or later-declared helper, wrong arity | Declare helpers before callers; no recursion |
