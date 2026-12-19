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

## A02 · Offline usage replay

Run `python3 tools/pilot_ledger.py < build/events.jsonl` with trusted events for all scheduled jobs. The input may be shuffled. Each run uses consecutive sequence numbers starting at zero. Each usage event holds deltas, including repairs and failed attempts. The last event is the validator outcome. For example, a single run's records could look like this.

```jsonl
{"run":"P02-f1-r1-apl","seq":0,"input_tokens":10,"output_tokens":3,"calls":1,"repairs":0,"repeated_reads":0}
{"run":"P02-f1-r1-apl","seq":1,"agent":"modelA-v1","outcome":"accepted","friction":"none","elapsed_ms":25}
```

Use null for missing input or output usage. Count tool replies already included in model input only once. Use the outcome and friction enumerations in tools/experience.py. The replay rejects incomplete schedules, duplicate sequences, internal gaps, inconsistent model assignments and observed over-budget acceptances. It reports task summaries and edit-only totals per arm and agent. P01 stays outside the edit denominator. A missing usage count makes the affected total unknown. No accepted edits makes cost per acceptance undefined.

The synthetic regression uses 15 edits per model and arm. Ten successes at 13 tokens each plus five timeouts at 26 tokens each give 260 tokens and 26 tokens per acceptance. These are invented checks of the arithmetic. Real usage capture, billed-cost accounting, model identity verification and enforcement of live limits still require trusted runner integration.

## Frozen language sources

Schema 2 distinguishes the language baseline (76d658a) from the protocol revision (2722ce3). From a trusted full Git checkout, export the language tools into a fresh directory before preparing worker images.

```sh
python3 tools/pilot_baseline.py build/a05-language
rustc --edition=2021 -O build/a05-language/compiler/aplc.rs -o build/a05-language/aplc
```

The exporter checks the entire Git tree against a pinned object ID. A mirror can supply an identical tree with --revision. It never falls back to the working tree. Keep source checkout, manifests, context links and evaluation assets outside the worker. Expose only selected commands, the assigned fixture and matched instructions. The frozen guide and README reference the old examples and must be reviewed for task leakage before preparing the matched instructions.

## Live calibration outside A05

Two fresh, tool-free sessions from one model family each received the P02 request and the starter in one language. Both produced a correct first expression. The reviewed responses in [live_smoke.py](live_smoke.py) each passed 216 combinations including zero and the largest signed integer. Run `python3 benchmarks/agent/live_smoke.py` to replay those expressions. Token usage and comparable latency were unavailable. This tiny exercise provides no ranking. No enhanced Rust arm or isolated edit runner was involved.

For a manual trial run `python3 tools/trial.py P02 apl /tmp/trial-apl`. Give a fresh agent only that directory. Repeat with rust and a separate destination. Capture revision, model, task, total input and output tokens including retries, time and independent pass/fail. The exporter never executes submitted code. Use a separate isolated evaluator for submissions. The network isolation probe is still blocked here.
