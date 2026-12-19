# A01 · Pilot inputs and evaluator preflight

Run from a trusted checkout at the pinned experiment revision. Use Python 3.12 for the frozen order.

```sh
mkdir -p build
python3 tools/pilot.py
python3 tools/pilot.py --schedule > build/pilot.jsonl
python3 -m unittest discover -s tests -v
```

The validator checks the exact [manifest](manifest.json) and fixture bytes against SHA-256 pins in trusted source. A deliberate revision needs new pins and a new batch. The schedule generator launches no workers. Its family numbers are placeholders until real model versions and harnesses are frozen. Each task sees all six arm orders once across families and repeats. P01 has 18 read-only retrieval jobs. P02–P06 have 90 edit jobs. T01–T12 are future service specifications only. See the [decision rules](../../docs/rust-comparison.md).

## Trial boundary

Give a worker only its selected source and matched public instructions. Do not expose the pilot checkout, this guide, other arms, tests or the private evaluator. Enhanced Rust and ordinary Rust use identical source. Only tools differ. The schedule specializes the manifest's path list to exactly one file per edit job. P01 returns a symbol, direct caller and unit with no edits.

For edits the arguments are signed decimal i64 values in manifest order within the requested domain. Rust uses a trusted wrapper calling solve and printing the result, edition 2021 with overflow checks enabled. APL uses the checked native build and positional inputs. Require a fresh artifact and exactly one decimal line per case. A crash, timeout, missing validation or wrong value fails. Do not use an old executable after a failed build. Collect structure and contract evidence independently. A worker cannot supply its own flags. The pure grade_edit function tests the decision on trusted observations only. It does not isolate or run submissions.

## Controlled local dry run

A separate evaluator outside the repository exercised 34 private cases per edit task, including boundaries and seeded inputs. The local case bundle SHA-256 was `4e4eac7c981cefe6bd22db8a4cbaabff3d20f5434bbcd8101b934c94669d7871`. Keep this calibration bundle separate from future unseen evaluation. The private inputs and corrected solutions are deliberately absent from Git.

| Control | APL | Rust |
|---|---:|---:|
| Correct edits passing all 34 cases each | 5/5 | 5/5 |
| Broken starters rejected by compilation or output | 5/5 | 5/5 |

The 340 successful output checks cover the two language implementations. These are controlled fixture checks, not model trials or proof parity results. [Public regression tests](../../tests/test_pilot.py) exercise changed hashes, order balance, ignored caps, constant answers, missing results, stale builds, weakened contracts, skipped validation and budget limits.

## Remaining before A01 acceptance

The local namespace isolation probe failed during network setup. Keep arbitrary worker execution off. Qualify a separate runner that enforces network, resource, file and evaluator isolation. Independently detect source and contract tampering, score P01 against unseen variants, test every negative control end to end and freeze private service payloads. Verify actual compiler, solver and harness versions in the runner. The public manifest records target settings only. No checklist completion or model performance claim follows from this preflight.
