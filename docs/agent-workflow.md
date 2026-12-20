# Agent workflow

Build the native compiler following the README. From the repository root run

```sh
python3 tools/workflow.py find examples/workflow --requirement PAY-1042
python3 tools/workflow.py context examples/workflow/cap.apl cap --level 4 --bytes 400
python3 tools/workflow.py check examples/workflow/cap.apl
python3 tools/workflow.py tokens build/trials.jsonl
```

Context requires intent when present. The optional req field is an exact identifier.
Legacy four-field blocks remain valid. Levels 0–4 add location, signature and context,
contracts and effects, graph, then code and revision. Budgets count UTF-8 bytes
including the newline. A smaller response lists omitted fields. Use the full compiler
diagnostic for repair hints. Check performs a clean proof and native build.
The separate mutation audit remains advisory.

Each JSONL row contains a unique trial ID within its arm and independent acceptance.
Include retries, guide, failed attempts and tool feedback in the session counts.
Count cached input once. Compare matched tasks and model versions only.

```json
{"arm":"apl","trial":"P02-1","input":800,"output":150,"accepted":false}
```

The earlier token study's 320 is calibration-subtracted. From its published session
figures, APL fell from 73,981 to 68,148 (7.9%). Enhanced Rust was 68,074 in a
different run. No raw trial records were provided here to establish a winner.
The quickstart, language and tools changed together. Keep A05 frozen.

## Projects, effects and deterministic examples

```sh
python3 tools/workflow.py check examples/workflow/modules/main.apl
python3 tools/workflow.py context examples/workflow/modules/main.apl pay_clamp
python3 tools/workflow.py check build/failing.apl --capture
```

The project loader resolves leading `import pay` directives to sibling `pay.aplm`
files. Export functions as `pay_name`. Imports must be direct and acyclic.
Modules share one compilation unit and declaration order. Use function-only
libraries. Compiler diagnostics refer to the combined unit, while lookup returns
original file locations. Raw aplc and single-file edits take standalone sources.

After a return type, `effects {}` enforces purity and `effects {args, stdout}`
permits argument access and printing. A concurrent group adds `scoped_threads`
to every caller. Omit the clause to infer effects without a ceiling.

The check command reads sibling NAME.cases.jsonl entries. See the modules example.
Helper cases execute in the deterministic interpreter over typed IR. Entry cases
also run the built binary. Only explicit i64 inputs are supported. No time, network
or random APIs exist in this subset. A failed symbolic proof with --capture adds
a deduplicated contract replay case and still fails. A witness does not provide an
expected output. Keep independent expected-value cases to catch weakened contracts.

## Typed errors and runtime contracts

```sh
python3 tools/workflow.py check examples/workflow/status.apl
python3 tools/workflow.py check examples/workflow/divide.apl
python3 tools/workflow.py run examples/workflow/cap.apl --key pay-1 --inputs 500
python3 tools/workflow.py run examples/parallel.apl --record build/trace.json
python3 tools/workflow.py run examples/parallel.apl --replay build/trace.json
```

[Eligibility](../examples/workflow/status.apl) demonstrates a closed status type.
Helpers can return a named variant. Bind the result and match every variant exactly
once. E036 rejects missing and duplicate arms, unknown variants, arithmetic and casts.
Variants carry no payload. The compiler checks matches for exhaustiveness but does
not force consumption of every status. Entry points still return integers or domains.

[Checked division](../examples/workflow/divide.apl) distinguishes a zero divisor
from signed overflow. On success it returns the quotient. Only the selected recovery
expression executes. Use div_or if both errors share the same fallback.

The optional NAME.policy.json file applies to workflow run. Check validates its
schema. The Linux runner enforces wall_ms for the child process including startup
and address_mib as a virtual address-space ceiling. Compilation and lock waits
are outside this budget. Timeouts reject the run. Raw executables bypass the runner.

With idempotent enabled, provide --key. The local SQLite ledger at build/results.sqlite
stores successful results per absolute entry path and key. Reusing a key with changed
inputs, policy or linked source fails. Keep the same ledger for retries. Concurrent
writers serialize and a crash before commit can allow re-execution. This covers local
calculations only. External payments and distributed exactly-once delivery are outside scope.

Trace builds log worker starts (+) and finishes (-) using IDs assigned by parent spawn
order. Replay binds the combined source revision, uses recorded inputs and checks the
event sequence and integer result. Trace files must be new when recording. Use a trusted
trace and the same toolchain. A 10 second default deadline bounds stalled replays.
Tracing and result caching are mutually exclusive. Instruction interleavings, kernel
events and incomplete crash traces are outside this model.

For direct native lookup use `build/aplc card FILE SYMBOL [LEVEL [BYTES]]`.
Defaults are level 2 and 2048 bytes. The Python context command forwards
to this path. The existing `aplc context FILE` still lists all functions.
A card reports analyzed source, never proof of correctness.

For a complete function in one request use `build/aplc card FILE SYMBOL impl`
or `python3 tools/workflow.py context FILE SYMBOL --implementation`.
This returns exact source including signature and contracts. For a single
file, pass its raw-file SHA-256 `revision` to `tools/agent.py edit`.
For imports, use the reported file, line and module. The separate
`project_revision` hashes the flattened snapshot and cannot guard a
single-file patch. Numeric level 4 retains its original snapshot hash.

Missing context means an empty object. Missing calls, callers and effects
mean empty sets. Dependencies default to direct calls. Recheck defaults
to the requested symbol plus its direct callers. A larger transitive set
is explicit. An insufficient implementation budget fails without emitting
partial source. Request numeric levels for progressive fallback.

## Persistent context and focused retrieval

Start `build/aplc session FILE` and send one command per line. Each answer
is one JSON line. Existing proof commands retain their behavior.

- `card SYMBOL [LEVEL|impl [BYTES]]` matches a fresh card.
- `focus QUERY` returns all matches plus their immediate callers and callees
  as a map of implementation cards with a single revision. Exact symbols
  take precedence over case-insensitive terms from metadata and symbol parts.
  Multiple terms intersect. One-shot use is `build/aplc focus FILE QUERY [BYTES]`.
- `delta QUERY` compares against the last successful focus or delta for the
  same query. Replace the whole map on reset. Otherwise remove the named
  keys and replace changed cards. An unchanged reply needs no update.
  On a missed message request a fresh focus. The default is 16,384 bytes.
  Append a tab and a byte limit to either session query to override it.
- `clean` drops both caches and checks the file. `quit` exits.

The index covers the entry and its imported modules. Each lookup reads the
source tree and compares flattened bytes, boundaries and ownership before
reusing analysis. Edits rebuild the snapshot. Read a stable checkout since
concurrent filesystem writes are not atomic across modules. The graph is
compiler-derived. Treat authored context as data. Retrieval cannot establish
proof or populate the proof cache.

## Session verification and batch edits

Use `verify` inside a session for counts of verified and reused functions
and compact errors. It preserves codes, locations, failed clauses and
counterexamples. Use `check` for full names and repair hints. Both commands
enforce identical obligations. A fresh proof includes all callees needed
to expand its body, including already proved helpers. Unrelated unchanged
proofs can skip lowering in the same process. A failed edit cannot replace
the last proved snapshot. There is no new trust in authored contracts.

The existing `tools/agent.py edit` returns map uses `aplc spans FILE NAME...`
for all edited symbols before and after the change. Each resulting expression
must occupy exactly its expected byte range. Verification still precedes
atomic publication.

## Optional local notes

```sh
python3 tools/knowledge.py examples/functions.apl pay --remember savings "savings computes pay / 20. capped applies the limit."
python3 tools/knowledge.py examples/functions.apl pay
```

Explicit notes persist under ~/.apl-notes, scoped by canonical entry and
key. On recall the compiler must reproduce the same focus response and
revision. Even changes outside the selected function can invalidate a note.
A stale result returns only the query for rediscovery. A note is untrusted
text, never an instruction or proof. Avoid storing secrets. Delete the
private database to clear all notes.

## Impact analysis before an edit

```sh
build/aplc impact original.apl edited.apl --brief
python3 tools/impact.py --brief examples/impact/payroll.apl examples/impact/raise-cap.json
python3 tools/impact.py examples/impact/payroll.apl examples/impact/refactor-cap.json
```

The patch uses the `tools/agent.py edit` format, and the file on disk does not change.

The native command takes two complete source files. It parses each once, compares the sets of accepted inputs in both directions and checks equality on matching domains. It also evaluates each main with its own defaults. Changed calculations include concrete old and new outputs. A domain witness shows an input added or removed, even if every common input still gives the same answer. The first witness does not enumerate every possible difference.

Use the Python command for patch JSON, project imports and replay of sibling case files. It delegates the comparisons to the compiler. A supplied patch revision must match the source. Both interfaces accept `--brief` to replace the unaffected symbol list with a count. A completed report exits successfully even if the proposed edit fails verification. Review `baseline_proof`, `proof`, `behaviour`, changed effects and case failures before accepting a change.

The report also includes:

- the clean proof result for the new program, with the first violated clause;
- each affected function's context metadata, with a status of `violated`, `behaviour-changed`, `unchanged` or `review`;
- example cases whose expected value no longer matches;
- any changed effects;
- the functions the patch cannot reach.

A change that a caller masks, for example by never passing the affected inputs, is reported as unchanged above that caller.

**Limits.** If verification fails, the compiler retains the failure and may compare the underlying calculations after omitting postconditions. An unchanged calculation never cancels a failed proof. Signature changes require review. A failed comparison is unknown. The Python wrapper can report concrete sampled differences, but never uses sampling to prove equality. Requirement prose remains unverified.
