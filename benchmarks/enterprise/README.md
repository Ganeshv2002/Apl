# Enterprise diagnostics outside A05

## P0 context probes

Build with rustc 1.85.1 -O, Linux and Z3 4.13.3. Run
`python benchmarks/enterprise/probe.py build/aplc focus` with tiktoken 0.14.0.
The pre-change binary at 21ebdb3 takes the base argument instead. Each case
has a warmup followed by 15 measured requests on 1,002 functions. The first
session build reused analysis without a task index. The full build adds
indexed selection, one shared revision and changed-card responses.

| Operation | Median ms | o200k_base response tokens |
|---|---:|---:|
| Original fresh implementation | 7.419 | 78 |
| Session build, fresh | 7.389 | 78 |
| Session build, warm | 0.057 | 78 |
| Full build, fresh | 6.763 | 78 |
| Full build, warm | 0.058 | 78 |
| Three separate warm cards, JSON array | 0.146 | 222 |
| Same three symbols selected by PAY-100 | 0.069 | 160 |
| Repeat unchanged query | 0.065 | 6 |

The probe also requires three same-width changes to reach the consumer
as single-card updates. Warm times exclude startup and initial indexing.
These are response measurements only. See [samples](context.jsonl).

## P1 verification and edits

Save the P0 binary at build/p0 and the current one at build/aplc.
Run proofs.py then edits.py from this directory's path at the repository
root, passing both paths in that order. The first interleaves 16 measured
session edits following two warmups on 2,503 functions. Both builds
rechecked fee, bill and main and produced identical check reports.
Median latency fell from 10.945 to 9.375 ms with overlapping sample ranges.
A concrete divide by zero still failed with E007. The separate symbolic
divide-by-zero probe reduced the error from 71 to 40 response tokens by
omitting the hint and retaining the witness. Eight verified return spans
before and after a batch took 36.470 ms individually versus 5.293 ms
batched over ten alternating trials. This timing excludes proving and
publishing the edit. See [samples](verification.jsonl).

## P2 local notes

`python benchmarks/enterprise/notes.py` compares 15 cold processes for
a full focus response with a previously saved human summary of the same
calculation. The summary reduced 168 response tokens to 28, but retrieval
increased from 5.633 ms to 52.338 ms including Python startup and native
revision validation. This is lossy and excludes the cost of creating the
note. It remains opt-in. See [samples](notes.jsonl).

## Live B01–B07

See the [results, design limits and reproduction instructions](results.md).
All three arms passed 26 changes each. The 30% token and 20% time savings
targets against enhanced Rust were missed.
