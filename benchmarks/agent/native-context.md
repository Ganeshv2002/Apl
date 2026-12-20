# Native context measurements outside A05

On Linux with rustc 1.85.1 -O, Z3 4.13.3 and tiktoken 0.14.0, rerun
[the original comparison](workflow-comparison.md) at c809b6e. Keep
build/workflow-raw.json across builds. After each rebuild run
`python3 benchmarks/agent/context_stages.py STAGE`. This checks decoded
responses against all 70 original cards and records seven cold process
samples per card under build/. Counts include the newline (o200k_base).
Times are wall-clock medians per lookup. Python rows use the original
single sweep. Native rows invoke aplc directly, excluding Python startup.

| Stage | Default tokens | Default ms | Full tokens | Full ms |
|---|---:|---:|---:|---:|
| Claude 34b5c71 (one format) | 1994 | 39.895 | 1994 | 42.002 |
| main 80c96a1 | 1156 | 49.175 | 2802 | 47.240 |
| Native, two passes | 1156 | 2.047 | 2802 | 4.517 |
| Native, one pass | 1156 | 1.820 | 2802 | 3.972 |

These measure retrieval only. Claude's card includes the return expression
and revision but lacks the complete source. The default card lacks both.

Save the first native binary as build/aplc-native. With the second build,
`python3 benchmarks/agent/context_scale.py build/aplc-native` interleaves
20 trials per binary after two warmups. The 20-module chain (400 helpers)
fell from 14.941 to 4.009 ms median with byte-identical L2 output.
Small-file timings include OS process noise. The scale test exposes the
cost of repeatedly analyzing each imported prefix.

## Full implementations

Run `python3 benchmarks/agent/implementation.py` after the third build.
Eight alternating pairs per symbol compare L4 (2,802 tokens, 3.938 ms)
with impl (1,743 tokens, 3.989 ms). This saves 37.8% of response tokens
and shows no latency improvement. The script checks exact code, metadata,
effects, graph defaults and raw file revisions against the originals.
The new form omits repeated fields and the already known single-file
location. It uses the edit tool's revision convention. Existing numeric
levels are unchanged (final L2 median 1.805 ms, 1,156 tokens).

## Python compatibility entry point

Before deferring the interpreter and ledger imports, L2 through the Python
entry point took 49.695 ms median versus 41.739 ms for Claude. After
deferring them it took 33.978 ms versus 39.352 ms in the same sweep.
All 70 decoded cards matched the saved main responses. Both reruns passed
the proof workload, including exact invalidation assertions. Use the native
command for the lowest startup overhead.

[Per-symbol measurements](native-samples.csv) include all seven fresh
process timings per native stage and all eight paired timings for the
implementation comparison. The Python columns use one process each for
the initial baseline and the final rerun. Times are milliseconds.
