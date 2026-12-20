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
