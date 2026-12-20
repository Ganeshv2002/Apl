"""Compare fresh native processes with compare_workflow.py's saved roadmap sweep."""
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import time

import tiktoken


def sweep(stage):
    encoding = tiktoken.get_encoding('o200k_base')
    reference = json.loads(Path('build/workflow-raw.json').read_text())
    rows = []
    for row in reference:
        if row['arm'] != 'roadmap' or not row['output']:
            continue
        expected = json.loads(row['output'])
        cmd = ['build/aplc', 'card', expected['file'], expected['symbol'], str(expected['level'])]
        samples = []
        for _ in range(7):
            start = time.perf_counter_ns()
            out = subprocess.check_output(cmd)
            samples.append((time.perf_counter_ns()-start)/1e6)
            if json.loads(out) != expected:
                raise ValueError((cmd, out, expected))
        rows.append(dict(file=expected['file'], symbol=expected['symbol'], level=expected['level'],
                         tokens=len(encoding.encode_ordinary(out.decode())), ms=samples))
    if len(rows) != 70:
        raise ValueError('Expected 14 symbols at five levels')
    for level in range(5):
        group = [r for r in rows if r['level'] == level]
        print(stage, level, sum(r['tokens'] for r in group),
              round(median(t for r in group for t in r['ms']), 4))
    Path(f'build/{stage}.json').write_text(json.dumps(rows, indent=2)+'\n')


if __name__ == '__main__':
    sweep(sys.argv[1])
