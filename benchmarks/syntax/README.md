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

## Sharing implementation context

[Second comparison](bundle.json) uses the same setup. Pass a fourth path
to run the new bundle arm. Use the final binary for both the third and
fourth arguments to compare retrieval on the same range syntax.
The runner reconstructs the original cards and checks their full content.

| Mode | Response tokens | Median ms for five requests | Checks |
|---|---:|---:|---:|
| Original, separate calls per symbol | 1,079 | 97.55 | 1,546 |
| Ranges, separate calls per symbol | 1,002 | 86.73 | 1,546 |
| Ranges, one bundle per task | 779 | 41.92 | 1,546 |

Compare timings within a run. System load varied across runs.
For one symbol a bundle cost three extra tokens. Prefer a single card there.
For P04 (four symbols) sharing the revision saved 111 tokens after ranges.

## Small-file prompts

Run `python3 benchmarks/syntax/prompts.py` after compiling to build/aplc.
[Results](prompts.json) count fresh prompts with the same instructions,
task, examples and complete single-file source. Ordinary Rust matches
sessions.prompt byte for byte. APL gets a guide on each task.
This is a separate raw-source experiment without cards or revision hashes.

| Five prompts | Input tokens |
|---|---:|
| Ordinary Rust | 1,099 |
| APL with full quickstart | 5,982 |
| APL with help arithmetic | 1,967 |
| APL with help arithmetic and ranges | 1,907 |

Most savings come from selecting a relevant guide. The shorter version
omits diagnostics and workflow instructions. The benchmark measures prompt
rendering with guides loaded, excluding system messages, output, model
latency, cache pricing and retries. It cannot show whether agents need
more repairs. Use the full quickstart for onboarding and unfamiliar tasks.

## Do smaller layouts preserve patches?

Run `python3 benchmarks/syntax/layout.py` to [replay](layout.json) the
five previously accepted native answers from session-results.json.
The script first checks each original edit against the reviewed control
or its reviewed digest. It then tries the exact same replacement strings
on temporary layouts. Only matching patches are built and graded.

| Range layout | Source tokens | Prompt tokens | Patches applied | Cases passed |
|---|---:|---:|---:|---:|
| Indented | 418 | 1,907 | 5/5 | 1,546 |
| One line per function | 365 | 1,839 | 5/5 | 1,546 |
| Remove spaces around punctuation | 303 | 1,781 | 1/5 | 13 |

The last row loses four exact substring matches. This measures compatibility
with old patches. A new model could generate different edits. These layout
transforms are fixture experiments only. Never rewrite arbitrary source
this way. Even a line comment can change the meaning of a flattened file.

For background, [To Diff or Not to Diff?](https://aclanthology.org/2026.findings-acl.1483/)
studies adaptive edit formats and [Diff-XYZ](https://arxiv.org/abs/2510.12487)
tests how diff representation affects different tasks. The next test should
randomize fresh agent sessions and include retries and rejected changes
before choosing a default.
