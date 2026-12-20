"""Interleave a previous aplc card binary with the current one on a module chain."""
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time


def run(previous):
    with tempfile.TemporaryDirectory(dir='build') as folder:
        root = Path(folder)
        for i in range(20):
            header = f'import m{i-1}\n' if i else ''
            body = ''.join(f'fn m{i}_f{j}(x: Int) -> Int {{ return x + {j} }}\n'
                           for j in range(20))
            (root/f'm{i}.aplm').write_text(header+body)
        entry = root/'main.apl'
        entry.write_text('import m19\nfn main() -> Int { return m19_f0(2) }')
        samples = {previous: [], 'build/aplc': []}
        reference = None
        for i in range(22):
            for binary in list(samples)[::1 if i%2 else -1]:
                start = time.perf_counter_ns()
                out = subprocess.check_output([binary, 'card', entry, 'm19_f0'])
                elapsed = (time.perf_counter_ns()-start)/1e6
                if reference is not None and reference != out:
                    raise ValueError('Response drift')
                reference = out
                if i >= 2:
                    samples[binary].append(elapsed)
        for name, times in samples.items():
            print(name, statistics.median(times), times)


if __name__ == '__main__':
    run(sys.argv[1])
