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
