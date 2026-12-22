# Compact contract experiment

Run from the repository root with Python 3.12 and tiktoken 0.14.0
(o200k_base). Compile the previous driver at 8d383dc and the current one
in separate checkouts with `rustc --edition=2021 -O compiler/aplc.rs -o build/aplc`.
Pass the old driver twice to isolate the effect of existing && syntax.

```sh
python3 benchmarks/syntax/run.py ../old/build/aplc ../old/build/aplc build/aplc
```

[First comparison](range.json) across P02–P06, with no changes to frozen inputs.

| Syntax | Starter tokens | Implementation response tokens | Output checks |
|---|---:|---:|---:|
| Repeated clauses | 478 | 1,079 | 1,546 |
| Joined with && | 440 | 1,026 | 1,546 |
| Joined with ascending bounds | 418 | 1,002 | 1,546 |

The runner rewrites only temporary copies, counts raw source and serialized
card responses separately (do not add them), then applies reviewed edits,
requires a verified build and checks every output against the existing oracle.
Retrieval time includes process startup, excludes grading and uses the median
of eight five-task totals after two warmups with alternating order. Response
counts include hashes, whose token lengths vary. Only P04 and P05 have
paired bounds. These numbers measure payloads, not live model usage, repair
rates or cost per accepted autonomous change. This study is outside A05.
