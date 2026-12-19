# Compiler foundation

The compiler now resolves APL once into a typed intermediate representation (IR). All commands operate on this representation. No new APL syntax is required. The original A05 compiler remains [pinned separately](../benchmarks/agent/README.md#frozen-language-sources).

## Try it

From the project root with Rust, a linker and the Z3 shared library installed, run the following.

```sh
mkdir -p build
rustc --edition=2021 -O compiler/aplc.rs -o build/aplc
build/aplc deps examples/functions.apl savings
build/aplc ir examples/invoice.apl
build/aplc invariants examples/batch.apl
build/aplc check examples/invoice.apl
```

### Find a change's impact

The first command asks what happens when savings changes. Its direct caller is capped. The recheck set includes savings, capped and main. Premium is independent and stays out of the set.

| Field | Meaning |
|---|---|
| signature, contracts, context | Declaration, declared requirements and promises, and authored descriptions |
| line, bytes | One-based start line and half-open UTF-8 byte range of the declaration |
| calls, dependencies | Direct callees and the full transitive set of callees |
| callers, recheck | Direct callers and all potentially affected functions including the queried symbol |
| ownership, effects, captures | Current value policy, possible transitive operations and copied inputs per local concurrent group |
| verification | Always not-run for this cheap query. Run check or use a session for proofs. |

Sets are sorted by name. Calls from contracts, both branches, concurrent bindings and fold reducers count even when a particular input would skip them. This conservative graph is scoped to the source file. E031 means that the requested function does not exist. Project-wide lexical search remains available through the Python context command.

### Inspect the representation

The [front end](../compiler/frontend.rs) resolves parameter types, fields, lists, scopes, arity and earlier declarations. [Typed nodes](../compiler/ir.rs) distinguish integer values from comparison predicates. Each function keeps its original parameter types alongside flattened scalar parameters. Groups with multiple bindings are parallel. The [analysis pass](../compiler/analysis.rs) checks scopes and resolved calls before the [Rust backend](../compiler/backend.rs) or [verifier](../compiler/proof.rs) consumes the IR.

The ir command emits schema 1 with record layouts and functions in declaration order. A binding is a triple of name, input flag and value. Each expression starts with its type, zero-based UTF-8 byte offset and operation. For example, an integer literal at byte 30 is `["Int",30,"literal",7]`. The internal Bool tag describes comparisons only. A fold retains its list, length, seed and reducer. The IR command checks structure without running proofs or executing the program.

Python decodes this representation for interpretation, inspection and independent arithmetic verification. Rename uses native token spans. The old Python parser and emitter live only under tests to catch migration regressions. The two verifiers now share parsing, so compare against independent examples and negative source tests as well as each other.

## What invariant inference guarantees

The [inference pass](../compiler/invariants.rs) recognizes direct recurrences from the reducer's final expression. It does not trust names, comments or unproved contracts. Let i be the number of processed items, prefix the first i values and initial the fold seed.

| Recognized update | Inferred accumulator after i items |
|---|---|
| Add item in either order | initial + sum(prefix) |
| Subtract item from accumulator | initial − sum(prefix) |
| Multiply in either order | initial × product(prefix) |
| Minimum in either order | Minimum across initial and the prefix |
| Add or subtract a fixed integer k | initial ± i × k |

The compiler asks Z3 whether the empty prefix, an arbitrary next step or the decreasing measure could violate the recognized rule. The summary uses mathematical integers. The existing proof pass still establishes checked arithmetic, reachable call requirements and results on the actual fixed list. A bad inferred rule fails with E032. Inconclusive induction fails with E018. The invariants command reports results only after verification.

An unfamiliar reducer receives bounds-only and a null accumulator invariant. The cursor ranges from zero through the fixed length, with length minus i steps remaining. The compiler still expands every fold of 1–64 elements. Inference does not remove that limit, prove arbitrary loops or authorize unchecked optimizations.

## Ownership and effect rules

### Enforced today

Every current runtime value consists of immutable signed integers. Passing a scalar, record field or list element copies a value. There are no mutable aliases, borrowed handles or destructors. Local names cannot be rebound. A concurrent group reads only bindings visible before it starts. Its results become available together after the join. A sibling read is rejected before code generation.

The compiler computes each function's effect set in declaration order. It unions direct effects with all callees' effects, including calls in contracts. Input declarations imply args, main implies stdout and concurrent groups imply scoped_threads. Captures list the union of scalar reads for each local group, including qualified record fields and list elements. These are possible effects on successful paths. This model excludes diagnostic output, resource exhaustion, panics, timing and scheduler behavior. An empty set does not certify total correctness.

### Design for future non-copy values

This section is a design contract for future language work. None of the following operations are new syntax today.

| Operation | Required state | Result or failure |
|---|---|---|
| Move an owned value | Live owner with no outstanding loans | Destination becomes sole owner. Source becomes unavailable. |
| Shared read | Live owner without exclusive loan | Multiple readers may coexist until their last use. |
| Exclusive write | Live owner without any loans | Only the exclusive borrower may access it until release. |
| Branch merge | Value live on every incoming path | A possible move prevents use until definite reassignment. |
| Start a child task | Transferable owned capture or scoped immutable loan | Reject escaping loans and nontransferable nested handles. |
| Await or cancel | Every live loan is valid across suspension | Join children before owner cleanup. Preserve primary and cleanup failures. |
| Return or fail | No borrowed value escapes its owner | Release each remaining owner once in reverse acquisition order. |

Represent moves, loans, suspension points, cleanup and control-flow edges explicitly in a future IR revision. Analyze to a fixed point over the graph. Track ownership of fields separately or reject partial moves until supported. A call's effect set must fit its caller's declared capabilities. Block file, network, clock and mutable-state effects in proof expressions. Unknown foreign effects must never default to pure. Include ownership and effect summaries in future cross-module cache keys.

Before enabling these features, test use after move, mutable aliasing, branch-only moves, nested handles, cancellation during cleanup, duplicate release and hidden effects in contracts. Current tests cover immutable captures and propagation only.

## Regression checks

```sh
python3 -m unittest discover -s tests -v
rustc --edition=2021 --test compiler/aplc.rs -o build/native-tests
build/native-tests
python3 benchmarks/incremental.py
```

The Rust test injects incorrect initial and step rules. The Python suite checks compiler behavior and compares generated arithmetic with the frozen reference parser in debug and optimized builds. The edit replay compares session results against clean proofs.
