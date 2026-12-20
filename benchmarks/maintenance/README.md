# Repeated impact review

A local benchmark for four consecutive edits to a 65-function program.
The edits reduce a payroll cap twice, refactor it without changing its
value, and restore the original formula. The runner checks that each
revision proves, exactly four expected functions are affected, and three
edits change the output. It uses the same Python front door for all arms.

| Implementation | Median time for four reviews | Median response tokens |
|---|---:|---:|
| 82c36bf | 2,624.334 ms | 2,743 |
| Native comparison, full | 518.941 ms | 2,799 |
| Native comparison, brief | 491.983 ms | 982 |

[Raw measurements](results.json) include five measured rounds after one
warmup, reversing order between rounds. Linux x86-64, rustc 1.85.1 -O,
Z3 4.13.3, Python 3.12, tiktoken 0.14.0 o200k_base. The compact response
replaces the unaffected list with its size and removes indentation.
Both new modes include the original proof status. Full reports grew slightly.

Use separate checkouts at 82c36bf and this revision. In each run
`mkdir -p build && rustc --edition=2021 -O compiler/aplc.rs -o build/aplc`.
Then in the current checkout run
`python3 benchmarks/maintenance/run.py /path/to/baseline .`.
The files are synthetic. The timer measures CLI impact analysis, including
startup. Token counts are for its stdout. This does not measure model usage,
autonomous acceptance or the cost of maintaining a production service.
