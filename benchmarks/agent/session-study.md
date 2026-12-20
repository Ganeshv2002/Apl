# One-shot agent edit study outside A05

## Live results on 20 December 2026

[All 20 trials](session-results.json) used Codex CLI 0.172.0-alpha.2
with gpt-6.3-astra. Native APL was 6ee8a19, Claude APL was 34b5c71.
Each arm passed 1,546 output checks. All ten APL edits also passed the
compiler proof gate. No proof equivalence is claimed for Rust.

| Arm | Accepted | Input | Cached subset | Output | Tokens per acceptance | Seconds per acceptance |
|---|---:|---:|---:|---:|---:|---:|
| Native APL | 5/5 | 74,752 | 34,176 | 99 | 14,970.2 | 7.624 |
| Claude APL | 5/5 | 75,475 | 34,560 | 99 | 15,114.8 | 7.592 |
| Ordinary Rust | 5/5 | 69,823 | 57,600 | 87 | 13,982.0 | 8.317 |
| Enhanced Rust | 5/5 | 70,047 | 34,560 | 83 | 14,026.0 | 7.742 |

Native APL used 0.96% fewer tokens than Claude APL and 6.73% more
than enhanced Rust. The large savings in [retrieval alone](native-context.md)
did not carry through to the same extent in these sessions. The native
arm repeated the guide and a separate revision for each function. A useful
next experiment would measure a single shared file revision and a shorter
task-specific guide with the same independent grader.

| Mean milliseconds per trial | Prepare | Agent | Grade |
|---|---:|---:|---:|
| Native APL | 15.03 | 6,929.44 | 679.12 |
| Claude APL | 101.25 | 6,769.76 | 721.15 |
| Ordinary Rust | 0.16 | 7,748.08 | 569.15 |
| Enhanced Rust | 261.32 | 6,876.89 | 603.95 |

The 86 ms preparation saving over Claude APL was smaller than the observed
difference in agent time. One run per task and uneven cache hits leave
the timing ranking inconclusive. The measured totals include CLI startup
and grading but exclude the gap between collection and offline grading.
Eighteen submitted patches produced the exact control sources. Both APL
P02 patches reversed the outer min arguments. Those two source digests
were reviewed and pinned before grading.

## Design

Use the public P02–P06 starters pinned by tools/pilot.py. P01 is read-only.
Run five tasks in four arms with one fresh session per edit. Rotate arm
order per task. The Claude arm means APL at 34b5c71. All arms request
the same Codex model. This is a small, one-shot screen of the supplied
context and patch workflow. It cannot measure interactive tool selection,
repair loops, repeated reads, or model-family generalization.

- Native APL receives the quickstart and complete impl cards.
- Claude APL receives its quickstart, original agent cards and missing
  input and let bindings from the fixture.
- Rust receives the original Rust starter.
- Enhanced Rust receives the identical starter plus direct callers,
  rustc JSON diagnostic messages and failing public example observations.
  This enhancement is specific to these simple fixtures. It provides no
  proof and does not reproduce the earlier study's property checker.

Each agent receives the request, input names and public examples, then
returns a JSON patch. The harness applies all replacements in order.
An invalid patch fails. There is no calibration subtraction. Count actual
input (including cached tokens once) plus output (including reasoning once).
Sum setup, agent and independent grading time for every attempt, including
failures, and divide by accepted changes. Separate offline review time is
excluded. An incomplete set cannot produce a comparison.

## Local checks

Build both checkouts with rustc 1.85.1, edition 2021 and -O. Use Z3 4.13.3.
From the new checkout run the following with the Claude tree at ../claude.

```sh
python3 benchmarks/agent/grade_sessions.py ../claude
python3 -m unittest discover -s tests -v
```

The local controls rejected all 15 broken starters and accepted all 15
reviewed fixes (five each for Claude APL, current APL and Rust). Both
Rust arms share one evaluator. Each implementation passed 343 cap cases,
100 signed division cases, 90 basis-point cases, 1,000 digit permutations
with repetition and 13 clamp cases. APL also required a fresh proved build.
These 4,638 successful output checks are evaluator controls only.

Offline o200k_base counts for the five serialized user prompts were 6,382
native APL, 6,749 Claude APL, 1,099 Rust and 1,327 enhanced Rust. They
exclude system instructions, model responses and runtime overhead. Each
APL prompt includes a guide. Rust assumes prior language knowledge.

## Live collection

Running sessions.py sends the task inputs described above to OpenAI via
Codex CLI. Use an authorized account and a fresh output file. The collector
disables shell tools, requests read-only execution and accepts only one
completed turn with usage. No generated source executes during collection.

```sh
python3 benchmarks/agent/sessions.py ../claude build/attempts.jsonl
python3 benchmarks/agent/grade_sessions.py ../claude --attempts build/attempts.jsonl > build/graded.json
```

Review each resulting source before grading. The evaluator permits only
pinned starter bytes, reviewed control transformations and individually
reviewed task/arm/SHA-256 tuples. An unrecognized source blocks grading.
Review signature, helpers, allowed scope and contracts independently before
adding any digest. Never add a digest solely because tests pass. Keep the
frozen manifest, fixtures, baseline and A05 schedule unchanged.
