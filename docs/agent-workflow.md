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
