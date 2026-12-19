# Payroll comparison · APL 0.2 and handwritten Rust

Run `python3 benchmarks/run.py` at repository root with rustc on PATH. Requires Linux, a working linker and loopback TCP. Outputs go to build/compare. The accompanying archive includes measured samples in results.json. The source adapter assumes the three fixed input bindings of examples/payroll.apl.

Both programs run with rustc -O, edition 2021. Compare the same checked multiplication, bounds and output. Build times include a fresh Python CLI for APL. Both pass the source to rustc via stdin. Launch measures subprocess creation through output capture and exit. Both fixed-input examples print 400 and may be constant folded. Reported binary size is the unstripped file length.

For the following workloads the script extracts the check and calculation body of each program, replacing constants with parameters and printing with a return. Each is a non-inlined function in the same Rust harness. The host checks one million varying rows against the arithmetic oracle before timing. The comparison measures integration with Rust. APL cannot yet express that harness itself.

- Call time averages 5 million iterations with opaque inputs and output, including loop overhead.
- Box time includes input generation, calculation, heap allocation and release for 200,000 rows.
- Batch time averages five passes over one million preallocated triples of i64. Four-worker time includes thread creation, joins and summation.
- Loopback HTTP/1.1 uses a minimal test-only responder, one persistent connection, one outstanding request, 200 warmups and 2,000 measured requests per round. All responses are checked. Throughput is closed-loop and includes client overhead. P99 is the median of per-round 99th percentiles. This is not a saturation load test.

Order alternates per round after two discarded warmups. Results are medians on a shared Linux x86-64 AMD EPYC 9V74 environment, with 16 build pairs, 200 launch pairs and 24 host pairs. Resampling paired rounds with replacement (3,000 samples, Python random seed 7, ratio of medians) gave approximate 95% ranges of +5 to +18% for isolated call time and +51 to +86% for builds. All other timing intervals included zero difference. These intervals describe this run only. No measurement of peak memory or independent APL runtime throughput is implied.
