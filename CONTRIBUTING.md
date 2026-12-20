# Contributing to APL

We welcome small reproducible bug reports, independent benchmark runs,
documentation fixes and pull requests. A helpful first contribution is a
business rule that looks correct under its current tests but has a counterexample.

## Try the compiler

Use Linux x86-64 with recent stable Rust, a linker, Python 3.10+ and
libz3.so.4. On Ubuntu the system packages include build-essential and
libz3-4. From a trusted checkout run:

```sh
python3 tools/demo.py
mkdir -p build
rustc --edition=2021 -O compiler/aplc.rs -o build/aplc
export APL_COMPILER="$PWD/build/aplc"
python3 -m unittest discover -s tests -v
rustc --edition=2021 --test compiler/aplc.rs -o build/compiler-tests
build/compiler-tests
```

Rebuild after modifying the compiler. No model account is required.
The optional second solver is described in [native verification](docs/native-verification.md).

## Pick a contribution

- **New to compilers?** Turn a synthetic rounding or pricing rule into
  independent [example cases](examples/verification). Include boundary
  values and the expected outcomes in your own words.
- **Interested in performance?** Reproduce [the four-edit workload](benchmarks/maintenance)
  on another machine. Report versions, timing variation and output parity.
- **Interested in proofs?** Try changing a helper's input domain, a typed
  binding or a default. Compare both executables against the impact report.
  An unexpected claim of equivalence is especially useful.

Open an [issue](https://github.com/Ganeshv2002/Apl/issues) with the smallest
reproduction, expected result, actual result, OS and tool versions.
Use synthetic data. Keep credentials and employer code out of examples.

## Before sending a pull request

Use a branch in your fork. Keep changes focused, preserve diagnostic codes
and check both the interpreter and native compiler. Include positive and
negative tests. Keep generated files in build/. Do not modify the frozen
A05 tasks, reference answers, evaluator or split to improve a score.

Our primary measure is cumulative time and tokens per independently
accepted change, including retries and regressions. Separate model usage
from local CLI response sizes. Report slowdowns and inconclusive results.
For agent benchmark proposals, include the task definition, independent
acceptance checks and what data would leave the machine.

Open the pull request against main and request review from @Ganeshv2002.
No pull request should merge without the owner's approval.
