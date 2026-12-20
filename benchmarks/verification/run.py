"""Interleave fresh processes on a fixed verification and mutation workload."""
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

base, current = sys.argv[1:]
file = 'examples/functions.apl'
jobs = {
    'baseline_check':[base,'check',file],
    'exact':[current,'check',file],
    'modular':[current,'modular',file],
    'goals':[current,'goals',file],
}
samples = {key:[] for key in jobs}
for n in range(10):
    for name in list(jobs)[::1 if n%2 else -1]:
        start = time.perf_counter_ns()
        p = subprocess.run(jobs[name],capture_output=True,check=True)
        elapsed = round((time.perf_counter_ns()-start)/1e6,3)
        result = json.loads(p.stdout)
        if result.get('status') != 'proved':
            raise ValueError(result)
        if n:
            samples[name].append(elapsed)
print(json.dumps({name:dict(ms=values,median=statistics.median(values))
                  for name,values in samples.items()},indent=2))
