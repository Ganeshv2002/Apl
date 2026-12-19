# Compile-time feedback cost

Median wall time over 24 rounds after two warmups with alternating order. Linux x86-64, rustc 1.100.1, shared workspace. Each command starts fresh. These measurements include process startup. They do not include model inference or a repair cycle.

| Workload | Median |
|---|---:|
| Previous build then execute to discover invalid fixed rate | 72.27 ms |
| New build rejects the same invalid rate before rustc | 3.07 ms |
| Symbolic check finds possible intermediate overflow | 14.39 ms |
| Symbolic check proves safe split calculation | 20.19 ms |
| Previous build of valid split calculation with constants | 70.87 ms |
| New build of same constants | 73.30 ms |
| New build with three symbolic inputs and same defaults | 90.35 ms |

A fixed failure cost approximately 23.5 times less wall time. Expect additional cost when proving a valid general expression. A successful proof of one input family can replace many example executions for a specific property. These results do not establish end-to-end gains for agents. [Raw samples](results/gate.json).

Reproduce on Linux from a full clone. The previous compiler needs the historical source shown below. The script uses assertions, so leave Python optimization disabled.

```sh
mkdir -p build/gate
git show 95dc30e88e960df1864ad1dba3b0355d1608b83b:compiler/aplc.rs > build/gate/previous.rs
rustc --edition=2021 -O build/gate/previous.rs -o build/gate/old
python3 benchmarks/gate.py
```
