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

These measure retrieval only. Claude's card includes the return expression
and revision but lacks the complete source. The default card lacks both.
