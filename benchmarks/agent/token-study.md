# Agent token study (December 2026)

A small subagent study of the A01 fixtures P01–P06, run outside A05. A05 still uses its frozen language snapshot and is unaffected.

## Setup

- Three arms: ordinary Rust, enhanced Rust (callers lookup, JSON diagnostics, and a bounded property checker in place of a prover, because Kani could not be installed) and APL.
- One model family, one repetition per task, and isolation by instruction only.
- Hidden oracle cases graded every edit. The grader accepted all reference solutions and rejected every broken starter and mutant.
- **Learning cost is measured separately.** Each trial had a matched calibration agent that read the same TASK.md and guide, then stopped. Task tokens are the trial's tokens minus its calibration's.

## Results (edits P02–P06, tokens per agent session)

| Run | Arm | Session tokens | Learning and overhead | Task tokens per edit | Accepted |
|---|---|---:|---:|---:|---:|
| 2: before | Rust | 67,735 | 67,153 | ~600 | 5/5 |
| 2: before | Enhanced Rust | 68,074 | 67,223 | ~800 | 5/5 |
| 2: before | APL, full `usage.md` | 73,981 | 73,208 | ~770–1,030 | 5/5 |
| 4: after | **APL, quickstart and new syntax** | **68,148** | **67,829** | **~320** | **5/5** |

Task tokens are a range wherever the two subtraction methods (per-trial pairing and median calibration) disagree.

- Learning APL dropped from about 6,000 tokens to about 600 above Rust.
- Task tokens per edit fell to about 40% of the enhanced-Rust figure.
- With learning included, APL sessions now match enhanced Rust.
- In run 3, agents learned once and then did all six tasks in one session (old guide). Extra tokens per edit were Rust 2,844, enhanced Rust 3,407 and APL 3,217. Run 3 counts extra tokens per task in a long session, so its numbers are not directly comparable to the table above.

## What changed between runs 2 and 4

The changes came from asking three agents to report where their tokens went:

1. A 600-token [agent quickstart](../../docs/agent-quickstart.md), with `aplc help TOPIC` for everything else. Reading the full guide had been about 70% of an APL edit's tokens.
2. A pitfalls section, and an explicit statement that callers see helper bodies. One agent had added an unneeded `ensures` because it guessed otherwise.
3. `max`, `div_or`, `&&`/`||` in conditions, and `I64_MIN`/`I64_MAX`. P03 became a one-token change (`div_or`) instead of a three-level nested `if`.
4. E011 and E012 name the violated clause, E017 says whether it found division by zero or overflow, and every proof error carries a hint.
5. `tools/agent.py edit` patches functions, return expressions and contract clauses, with no revision round-trip required.
6. `aplc build` prints a one-line proof result.
7. `audit` suggests stronger `ensures` clauses.

## Caveats

- One repetition, tiny tasks, a single model family, and a bounded checker instead of a prover in the enhanced arm. Rust arms were not rerun for run 4. Their run 2 numbers use the same protocol.
- Treat these results as a screen, not an A05 result.
