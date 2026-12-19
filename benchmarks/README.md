For the verified compiler with records and branches, see the [updated benchmark report](verified.md).

# Payroll comparison · APL 0.3 and handwritten Rust

Run `python3 benchmarks/run.py` at repository root with rustc on PATH. Requires Linux, a working linker and loopback TCP. Outputs go to build/compare. The script writes raw samples to build/compare/results.json. The source adapter assumes the three fixed input bindings of examples/payroll.apl.

Both programs run with rustc -O, edition 2021. Compare the same checked multiplication, bounds and output. Build times include a fresh aplc command for APL and rustc directly for Rust. The one-time compiler installation is excluded. Launch measures subprocess creation through output capture and exit. Both fixed-input examples print 400 and may be constant folded. Reported binary size is the unstripped file length.

For the following workloads the script extracts the check and calculation body of each program, replacing constants with parameters and printing with a return. Each is a non-inlined function in the same Rust harness. The host checks one million varying rows against the arithmetic oracle before timing. The comparison measures integration with Rust. APL cannot yet express that harness itself.

- Call time averages 5 million iterations with opaque inputs and output, including loop overhead.
- Box time includes input generation, calculation, heap allocation and release for 200,000 rows.
- Batch time averages five passes over one million preallocated triples of i64. Four-worker time includes thread creation, joins and summation.
- Loopback HTTP/1.1 uses a minimal test-only responder, one persistent connection, one outstanding request, 200 warmups and 2,000 measured requests per round. All responses are checked. Throughput is closed-loop and includes client overhead. P99 is the median of per-round 99th percentiles. This is not a saturation load test.

Order alternates per round after two discarded warmups. The broad suite measures 16 build pairs, 200 launch pairs and 24 host pairs. Measurements on shared hardware vary. No peak memory or independent APL runtime throughput is implied.

## Focused payroll comparison

Run `python3 benchmarks/run.py` then `python3 benchmarks/focus.py` from the same checkout. The second reuses the compiler and adapted sources produced by the first. It writes build/compare/focus.json. Both arms build fresh optimized executables on every trial with warm filesystem caches. Each build is checked for output 400 outside the timer. Function samples average 20 million non-inlined calls after one million warmups per process. They include the loop and optimization barriers. These are throughput-derived estimates for a single payroll input. Four warmup pairs are discarded. The interval uses 5,000 paired bootstrap resamples of the median ratio. No other work was added to the timed region.

| Trial | APL | Rust | APL relative difference | Approx. 95% interval |
|---|---:|---:|---:|---:|
| Fresh build, 120 pairs | 70.886 ms | 70.544 ms | +0.48% | −2.48% to +4.01% |
| Call, 100 pairs | 2.216 ns | 2.189 ns | +1.24% | −2.74% to +5.00% |

The shorter 16-pair build sample showed +19.48%, which prompted a longer run. Both datasets are retained in benchmarks/results. Use the longer run for the two targeted metrics. Neither the timings nor intervals establish general language parity. The host adapts the emitted main function into a callable kernel. This historical run predates user-defined functions.
