# Incremental proof benchmark

Run `python3 benchmarks/incremental.py` from the repository root with rustc and the Z3 shared library installed. The script writes build/incremental/results.json. See the [recorded run](results/incremental.json).

Two persistent native compiler sessions read the same file. One receives check and the other clean, with alternating order and an initial warmup. The synthetic 12-function fixture extends examples/functions.apl with eight unrelated helpers, each checked even though unused. Medians cover 12 pairs per case, including IPC, file reads, parsing and verification. Process startup, compiling to an executable, file writes and inference are excluded.

| Edit | Clean | Incremental | Rechecked | Median ratio |
|---|---:|---:|---:|---:|
| Change savings divisor | 25.81 ms | 7.49 ms | 3/12 | 3.45× |
| Change main input default | 25.83 ms | 3.53 ms | 1/12 | 7.32× |
| Repeat without edits | 26.98 ms | 0.34 ms | 0/12 | 79.83× |

The unchanged case includes a file reparse. Speedup depends on the number and cost of unaffected proofs. A shared helper used by every function may invalidate almost everything.

Separately, 100 seeded transitions across 12 source variants of the four-function fixture produced 58 successes and 42 failures. Incremental and clean sessions agreed on status, error code and source location throughout. This checks cache consistency, not independent soundness of the proof engine. The compiler tests also exercise deleted declarations, contract and concurrent edges, recovery and unchanged output after rejection.
