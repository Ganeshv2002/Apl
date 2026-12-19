# Agent lookup pilot

Six fresh agents from one model family, three questions, one agent per question per condition. Each had at most six read-only shell calls. The baseline used a source snapshot of v0.3 plus the README revision. The second group had the same sources with a first version of the context command, manually authored links and a hint to use that command. No native metadata block was present during this trial.

| Task | Reads before / after | Output bytes before / after | First read start to last read end, seconds |
|---|---:|---:|---:|
| Find contribution cap, rate units and validation in both engines | 5 / 1 | 9895 / 1212 | 11.21 / 0.09 |
| Explain range folding and the eager evaluation regression | 5 / 2 | 7985 / 5340 | 12.77 / 2.86 |
| Trace kernel extraction, parallel batch and row oracle | 4 / 1 | 9348 / 1195 | 10.25 / 0.07 |

All six located the requested source and explained its behaviour. Timings include model pauses between commands but omit setup, first decision and final answer. A one-read trial consequently measures shell time only. Do not extrapolate these values to end-to-end speed. See [command log](results/discovery.json). Each record contains relative start/end times and stdout plus stderr byte counts. No token telemetry was available.

Each baseline agent tried git grep on a snapshot without .git. Excluding those three calls leaves 11 reads and 26,577 bytes versus 4 reads and 7,747 bytes. The cards were written with knowledge of these questions. This tests assisted lookup on known topics. A controlled follow-up needs hidden questions, equal tool introductions, Git checkouts, unrelated repositories, repeated trials and independently scored edits. No evidence yet of cross-model gains.
