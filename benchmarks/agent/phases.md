# Running the six development checkpoints

These are manual engineering comparisons. Keep official A05 trials on the [frozen compiler](README.md#frozen-language-sources). Do not count calibration tasks as unseen work. Each checkpoint below is cumulative. Use separate worktrees or a fresh checkout for each comparison.

| Phase | Git commit | Exercise |
|---|---|---|
| 1. Agent calibration | 44a6707 | Export one P02 starter with tools/trial.py. Give the agent only that directory. Score independently. |
| 2. Cross-process verification | 7076e94 | Check a copy of functions.apl twice with cached, then change the savings divisor and compare with check. |
| 3. Compact context | 9d5e428 | Locate the cap calculation, its direct callers and the impact of changing it. Compare full context with the symbol card. |
| 4. Transactional edits | 8c99bee | Change two helpers in one patch. Replay the stale patch, then try a divide by zero. Verify unchanged bytes after rejection. |
| 5. Contract strength | 23a1fa0 | Audit savings and due. Explain each surviving alternative and test an independent example. |
| 6. Domain types | First revision containing examples/domains/contribution.apl | Swap amount and rate, confirm E033, repair and check the resulting amount. |

Rebuild in each worktree. Never reuse a compiler from another checkpoint.

```sh
mkdir -p build
rustc --edition=2021 -O compiler/aplc.rs -o build/aplc
export APL_COMPILER="$PWD/build/aplc"
python3 -m unittest discover -s tests -v
```

Use the [usage guide](../../docs/usage.md) at that revision for command examples. For a proper pair, assign the same outcome to two fresh sessions with the same model, context and limits. Alternate order. Keep the evaluator outside the agent worktree. Count failed retries. Do not send an answer key to the agent.

Record each attempt with these fields. Unknown measurements stay null. A manual row is separate from the 108-job ledger.

```json
{"commit":"","phase":0,"task":"","model":"","arm":"","input_tokens":null,"output_tokens":null,"seconds":null,"tool_calls":null,"repairs":null,"accepted":null,"failure":null}
```

## Engineering checks

The [fresh-process replay](reuse.py) starts the compiler for each check on a 12-function file. It alternates clean and cached order for 12 measured pairs after one warmup. The driver was built with rustc 1.100.1 on shared Linux x86-64. Times include process startup, parsing, proof and cache I/O. Run `python3 benchmarks/agent/reuse.py` on phase 6 after building the driver. [Recorded samples](reuse-results.json).

| Edit | Functions verified | Clean median | Cached median |
|---|---:|---:|---:|
| Savings divisor | 3/12 | 35.05 ms | 30.38 ms |
| Main default | 1/12 | 35.70 ms | 21.05 ms |
| Unchanged | 0/12 | 35.55 ms | 10.80 ms |

The capped symbol card was 402 UTF-8 bytes compared with 922 for native full-file context. These are different payloads. Byte counts do not establish agent token savings. No live agent advantage has been demonstrated.
