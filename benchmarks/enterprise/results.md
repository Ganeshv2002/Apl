# B01–B07 live results · 20 December 2026

**APL missed both efficiency targets.** Relative to enhanced Rust, it used
3.64% fewer tokens per accepted change and took 0.76% less time. The targets
were 30% and 20%. Relative to ordinary Rust, APL used 1.30% more tokens and
took 0.13% longer. One run with concurrent processes cannot establish a
timing advantage.

| Arm | Accepted | Input | Cached input subset | Output | Tokens per accepted change | Seconds per accepted change |
|---|---:|---:|---:|---:|---:|---:|
| APL | 26/26 | 499,851 | 468,310 | 566 | 19,246.81 | 4.104 |
| Ordinary Rust | 26/26 | 493,444 | 444,358 | 566 | 19,000.38 | 4.099 |
| Enhanced Rust | 26/26 | 518,778 | 452,131 | 566 | 19,974.77 | 4.135 |

| Workload | APL tokens / seconds | Rust tokens / seconds | Enhanced Rust tokens / seconds |
|---|---:|---:|---:|
| B01 · 1k lines · raise a charge ceiling | 13,790 / 5.31 | 13,761 / 5.39 | 13,788 / 5.68 |
| B02 · 5k · fix early truncation | 14,238 / 3.73 | 14,186 / 4.62 | 19,307 / 3.63 |
| B03 · 10k · change credits in two modules | 14,305 / 6.56 | 14,221 / 4.81 | 19,345 / 4.82 |
| B04 · 25k · extract a shared formula | 14,285 / 5.41 | 14,258 / 6.82 | 19,375 / 6.04 |
| B05 · 50k · repair a shared tax base | 14,320 / 7.01 | 14,249 / 6.91 | 19,380 / 8.33 |
| B06 · 100k · change a settlement chain | 19,458 / 11.91 | 14,274 / 9.51 | 19,403 / 14.59 |
| B07 · 1k · 20 sequential edits, total | 410,021 / 66.78 | 409,061 / 68.52 | 408,746 / 64.43 |

## What the comparison supports

- B01–B06 each started a fresh thread. The six-task totals were 90,396,
  84,949 and 110,598 tokens respectively. The runner's reported overhead
  varied sharply. B06 APL received 585 serialized prompt tokens and Rust
  received 491, yet their total difference was 5,184 tokens. The raw
  session difference cannot be attributed to the languages alone.
- B07 used one thread and evolving source per arm. Per change it consumed
  20,501 APL, 20,453 Rust and 20,437 enhanced Rust tokens. These small
  repetitive edits account for 20 of the 26 changes in each aggregate.
- [Prompt reconstruction](results/prompts.json) matched all recorded
  SHA-256 values. Across all changes new prompt text totaled 4,726 APL,
  4,313 Rust and 4,827 enhanced Rust tokens in o200k_base. This excludes
  conversation history and system overhead. The reported session figures
  above use actual Codex usage including cached input once. They measure
  token volume, not billing. No calibration was subtracted.
- All 78 submissions passed on the first turn. The agent could read symbols,
  preview patches and repair public failures. It never requested these
  actions. Every arm started with matched relevant helpers and the entry
  point. This leaves autonomous discovery, retries and long debugging
  sessions unmeasured. A follow-up should withhold the initial selection
  and measure searches, wrong turns and repairs on unfamiliar repositories.

## Scope and controls

Codex CLI 0.172.0-alpha.2 requested gpt-6.3-astra via ephemeral app-server
threads. The three arms ran concurrently on one Linux host, one scenario
at a time. Elapsed time includes startup, source generation, retrieval,
model calls, compilation and independent grading. B07 charges setup on the
first request. Each accepted change required a fresh binary and exact
output on three public and 64 withheld input checks. All 5,226 outputs
matched. Rust used rustc 1.85.1, edition 2021, -O and overflow checks.
APL at 8d21a65 also required a successful proof before building with Z3
4.13.3. That proof covers language safety and declared contracts. Functional
acceptance relies on an independent oracle. No proof parity is claimed for Rust.

The repositories are synthetic. Physical line counts include metadata and
up to four padding lines. Increasing size mostly adds unrelated fixed
tariff calculations. The active dependency graph is small. This measures
source filtering and build scale in a restricted pricing domain. It cannot
predict costs for maintaining production services. B04 supplies a placeholder
for the shared helper. B03 uses existing module boundaries. A bounded
expression editor re-emits validated arithmetic only and preserves declarations,
contracts and unrelated functions. No generated shell or raw Rust was executed.
Enhanced Rust adds caller information and a bounded public check to identical
Rust source. Its extra compilation time is included.

## Reproduce

Build build/aplc with `rustc --edition=2021 -O compiler/aplc.rs -o build/aplc`.
From the repository root, the following checks are offline.

```sh
python3 benchmarks/enterprise/controls.py
python3 benchmarks/enterprise/summarize.py benchmarks/enterprise/results
python3 benchmarks/enterprise/audit.py benchmarks/enterprise/results/trials.jsonl
python3 -m unittest discover -s tests -v
```

The audit uses tiktoken 0.14.0. The reference fixes passed 896 checks across
seven starting cases and two source languages before live collection. See
[trial records](results/trials.jsonl) and [aggregates](results/summary.json).
The collector uses a writable, authenticated Codex home. The following
opt-in run sends synthetic tasks, selected source, usage instructions and
public feedback to the configured model and consumes account usage.
Use a new output directory each time.

```sh
mkdir build/live-repeat
for c in 1 2 3 4 5 6 7; do
  for arm in apl rust enhanced; do
    timeout 1200 python3 benchmarks/enterprise/live.py "$c" "$arm" "build/live-repeat/$c-$arm.jsonl" &
  done
  wait
done
python3 benchmarks/enterprise/summarize.py build/live-repeat
```

Keep these results separate from A05 and the earlier P02–P06 one-shot
study. The task sets, model protocol and tools differ.
