# One checkout change in four languages

Four small, hand-written command-line programs use the same pricing rules.
The change moves the free shipping test from the original subtotal to the
discounted subtotal. Each source changes one identifier. This is a local
experiment with standard language tools. It does not measure developer
effort, model inference, or long-term maintenance costs.

## Rules and checks

Pass two canonical decimal integers, subtotal in cents (0 to 100,000,000)
and membership (0 or 1). Members get 10% off, with the discount rounded down
to a whole cent. Shipping costs 499 cents below 5,000 cents and is free
at or above it. Print the total in cents. Reject out-of-range integers
with a positive exit code and no stdout. Malformed strings, missing arguments
and numbers outside signed 64-bit range are outside the comparison.

The checked-in files contain the revised policy. The runner reconstructs the
old policy by replacing the threshold operand. Each version gets 100 valid
cases (18 chosen subtotals, 32 seeded ones, both membership states) and six
invalid cases. The common reference computes the member price by rounding
90% up, independently of the implementations' subtraction formula.
It was written for this experiment. This is a self-authored benchmark.

For example, a member with 5,500 cents pays 4,950 under the original rule
and 5,449 under the revised rule. At 5,554 and 5,555 the discounted prices
are 4,999 and 5,000. The shipping fee drops to zero at the latter.

| Implementation | Checks passed | Source tokens | Edit to first result | Fresh launch |
|---|---:|---:|---:|---:|
| [Python](checkout.py) | 212/212 | 88 | 13.97 ms | 14.39 ms |
| [JavaScript](checkout.js) | 212/212 | 116 | 69.03 ms | 62.39 ms |
| [Rust](checkout.rs) | 212/212 | 152 | 299.84 ms | 1.14 ms |
| [APL](checkout.apl) | 212/212 | 108 | 369.44 ms | 1.21 ms |

[Runner](run.py) and [raw inputs, versions and measurements](results.json).
Source tokens count each complete UTF-8 file including whitespace, CLI and
checks, using o200k_base. Counts were identical across the two versions
of each program. Built-in argument handling, assertions, formatting and
style affect these counts. The Python checks require assertions enabled.

Timings are medians of 12 trials after a warmup with rotating starting order
on one shared Linux x86-64 host. The first timer starts at writing the
already prepared new file and ends after checking the output for 5500 1.
Python and Node run directly. Rust uses rustc -O. APL verifies, emits Rust
and invokes rustc -O. The compiler itself is prebuilt. Fresh launch runs
another process on the same input without a rebuild. Both timers include
process startup, input parsing and output validation. Neither measures
in-process throughput. Small timing differences may be noise.

## A separate fault experiment

[Changing >= to >](boundary.py) at the shipping threshold causes all four
programs to charge 5,499 cents for a nonmember at 5,000 cents. The common
test expects 5,000. The broad assertion that the result is between zero
and subtotal plus 499 still holds. APL proves that bound and arithmetic
safety for allowed inputs. It does not prove the shipping policy from that
bound. Its mutation command found [a concrete witness](boundary.json)
where this alternative differs. A reviewer still needs the policy to
determine which version is correct. No third-party tools for the other
languages were evaluated.

## Reproduce from the repository root

Use the tool versions in results.json and the APL build prerequisites in
the repository README. The first tokenizer run may fetch the encoding.
Tests write only under build/. The frozen A05 benchmark is separate.

```sh
mkdir -p build
rustc --edition=2021 -O compiler/aplc.rs -o build/aplc
python3 -m pip install tiktoken==0.14.0
python3 benchmarks/checkout/run.py > build/checkout-results.json
python3 benchmarks/checkout/boundary.py > build/boundary.json
```
