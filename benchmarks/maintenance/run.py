"""Measure a series of related edits with the old and current impact CLI."""
from pathlib import Path
import json
import statistics
import subprocess
import sys
import tempfile
import time

import tiktoken

encoder = tiktoken.get_encoding('o200k_base')
example = Path('examples/impact/payroll.apl').read_text()
unrelated = ''.join(f'fn cost{i}() -> Int {{ return {i} }}\n' for i in range(60))
base = unrelated + example
versions = [base.replace('min(amount, 400)', expr) for expr in (
    'min(amount, 400)', 'min(amount, 300)', 'min(amount, 250)',
    'if amount > 250 { 250 } else { amount }','min(amount, 400)')]
expected = ['changed','changed','unchanged','changed']


def run(root, folder, brief):
    results = []
    for i, status in enumerate(expected):
        old, new = folder/'old.apl', folder/'new.apl'
        old.write_text(versions[i])
        new.write_text(versions[i+1])
        start = time.perf_counter_ns()
        out = subprocess.check_output([sys.executable,root/'tools/impact.py','--compiler',
                                       root/'build/aplc',old,new,*(['--brief'] if brief else [])],text=True)
        elapsed = (time.perf_counter_ns()-start)/1e6
        report = json.loads(out)
        if report['proof']['status'] != 'proved' or report['behaviour']['main']['status'] != status:
            raise ValueError(report)
        if set(report['behaviour']) != {'main','net','contribution','cap'}:
            raise ValueError(report)
        results.append(dict(ms=round(elapsed,3), tokens=len(encoder.encode_ordinary(out))))
    return results


if __name__ == '__main__':
    roots = list(map(Path,sys.argv[1:]))
    if len(roots) not in (1,2):
        raise SystemExit('usage: run.py BASELINE_ROOT [CURRENT_ROOT]')
    rows = {k:[] for k in ('before','after')[:len(roots)]}
    if len(roots)==2:
        rows["brief"] = []
        roots.append(roots[-1])
    with tempfile.TemporaryDirectory(dir='build') as tmp:
        for n in range(6):
            for key,root in list(zip(rows,roots))[::1 if n%2 else -1]:
                series = run(root,Path(tmp),key=="brief")
                if n:
                    rows[key].append(series)
    for key, series in rows.items():
        rows[key] = dict(trials=series, **{f'median_{unit}':statistics.median(
            round(sum(s[unit] for s in repeat),3) for repeat in series) for unit in ('ms','tokens')})
    print(json.dumps(rows,indent=2))
