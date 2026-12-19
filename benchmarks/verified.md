# Agent Programming Language · verified build benchmarks

[Compiler revision](https://github.com/Ganeshv2002/Apl/commit/76d658a9c66cb3892cf91992209e91b992c88f0e) · Linux x86-64 · rustc 1.100.1 · optimized builds · shared machine

The two calculations tested ran close to handwritten Rust. The fixed payroll build had a small measurable overhead. Both implementations use the Rust backend. These results do not establish general performance parity, whole-application throughput or agent productivity.

## Correctness

The local suite passed 37 tests with zero skips, including a usage regression test added alongside this report. Both proof engines checked all eight examples. The invoice test compared native execution and the interpreter to max(subtotal − credit, 0) for nine boundary pairs and 100 seeded random pairs. Other cases covered inactive branches containing division by zero, reachable overflow, calls with unmet contracts, swapped record layouts, incompatible record types, invalid argument counts, oversized lists, unsafe folds and recovery after failed edits.

Across 100 seeded edits of the four-function fixture, clean and incremental verification agreed on all 58 successes and 42 rejections, including diagnostic code and location. This tests consistency. A shared bug could affect both modes. See [tests](../tests/test_compiler.py) and [edit samples](results/verified/incremental.json).

## APL and Rust

Medians, with lower values preferred except requests per second.

| Workload | APL | Rust | Pairs |
|---|---:|---:|---:|
| Fresh fixed payroll build | 59.86 ms | 57.64 ms | 120 |
| Payroll call | 1.801 ns | 1.821 ns | 100 |
| Invoice calculation per row | 1.469 ns | 1.473 ns | 40 |
| Launch and capture payroll | 0.871 ms | 0.874 ms | 200 |
| Payroll with boxed output | 10.77 ns | 11.40 ns | 24 |
| One million rows, serial | 1.857 ms | 1.841 ms | 24 |
| One million rows, four workers | 0.836 ms | 0.896 ms | 24 |
| Loopback HTTP requests per second | 48,273 | 48,015 | 24 |
| Loopback HTTP p99 | 87.10 µs | 81.83 µs | 24 |
| Fixed executable, unstripped | 4,492,936 B | 4,492,936 B | 1 |

For elapsed time, APL relative to Rust, the paired bootstrap estimates were +3.85% for build (approximate 95% interval +0.07% to +6.62%), −1.08% for payroll calls (−3.66% to +1.23%) and −0.24% for invoices (−4.19% to +3.10%). Both call intervals include zero. HTTP p99 was 6.4% higher in this run. No intervals were estimated for the shorter host tests.

The [broad run](results/verified/broad.json) also measured 16 build pairs at 64.97 vs 60.45 ms and 24 call pairs at 1.803 vs 1.824 ns. The table uses the longer [focused run](results/verified/focus.json) for these two metrics. See [harness details](README.md). Payroll uses an adapted generated calculation in a common Rust host. Boxing, batch scheduling and HTTP belong to that host. Fixed arithmetic may be constant folded. Call measurements include loop overhead and optimization barriers.

## Records and object design

[The invoice benchmark](records.py) takes the generated helper directly from a checked [APL source](../examples/invoice.apl) and compares it to a [Rust struct method](invoice.rs) with matching guards and checked subtraction. Both are non-inlined. Before timing, each process checks one million varying pairs against an independent max formula. Each pair of processes alternates order between rounds. Discard two warmup pairs. Each process warms up once, then reports the median of five passes over one million preallocated rows. The table reports the median across processes. [Raw measurements](results/verified/records.json)

APL currently uses a record and an explicit function such as due(invoice). Field names identify data and the function identifies the rule. The native context command exposes the layout and direct calls. The compiler passes scalar fields without heap allocation. This supports a common use of objects. It does not implement inheritance, encapsulation boundaries or virtual dispatch. The comparison gives no evidence that agents need fewer tokens with either style. A useful follow-up would compare matched rule edits and field changes, measuring accepted patches, token use and time under equal tool access.

## Verification and build cost

One warmup and 12 measured rounds per example, alternating fixture order. Each check and build starts a new process. Builds include verification and rustc. Each binary's default output was checked outside the timed region. These examples differ in runtime inputs and generated code, so subtracting rows cannot isolate the cost of one language feature.

| Example | Check | Build |
|---|---:|---:|
| Invoice records and branching | 20.10 ms | 158.50 ms |
| Guarded division | 24.23 ms | 152.52 ms |
| List reduction | 20.06 ms | 147.73 ms |
| Scoped threads with constant inputs | 2.76 ms | 239.55 ms |
| Helper chain | 26.55 ms | 155.52 ms |
| Symbolic payroll | 20.72 ms | 150.53 ms |

In persistent sessions, the [12-function fixture](incremental.md) gave the following medians over 12 paired trials. Each request includes IPC, file reads, parsing and verification. No executable was generated.

| Edit | Clean | Incremental | Rechecked | Speedup |
|---|---:|---:|---:|---:|
| Shared helper | 26.51 ms | 7.73 ms | 3/12 | 3.43× |
| Main default | 23.46 ms | 3.84 ms | 1/12 | 6.11× |
| No edit | 23.32 ms | 0.34 ms | 0/12 | 69.37× |

## Reproduce

Start from the repository root with the [usage prerequisites](../docs/usage.md) and loopback TCP access. Keep Python assertions enabled. Run these sequentially to minimize interference. Each script writes under build/. The focused comparison uses artifacts from the broad run.

```sh
python3 -m unittest discover -s tests -v
python3 benchmarks/run.py
python3 benchmarks/focus.py
python3 benchmarks/incremental.py
python3 benchmarks/records.py
```
