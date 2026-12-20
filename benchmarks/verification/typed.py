"""Compare typed mutations and report sizes on unchanged checked-in programs."""
import json
import statistics
import subprocess
import sys
import time

import tiktoken

encoder = tiktoken.get_encoding('o200k_base')
jobs = [('domains/contribution', 'contribution'), ('domains/contribution', ''),
        ('workflow/status',''), ('invoice','due'), ('functions','savings')]
if len(sys.argv) != 3:
    raise SystemExit('usage: typed.py PREVIOUS CURRENT')
data = {}
for source, symbol in jobs:
    key = source + ('/' + symbol if symbol else '')
    rows = data[key] = {}
    binaries = [('before',sys.argv[1]),('after',sys.argv[2]),('summary',sys.argv[2])]
    for n in range(8):
        for mode, compiler in binaries[::1 if n%2 else -1]:
            command = 'mutation-summary' if mode == 'summary' else 'mutate'
            start = time.perf_counter_ns()
            raw = subprocess.check_output([compiler,command,'examples/'+source+'.apl',*symbol.split()],text=True)
            elapsed = (time.perf_counter_ns()-start)/1e6
            report = json.loads(raw)
            counts = {k:report[k] for k in ('gate','rejected','survived','equivalent','unknown')}
            row = rows.setdefault(mode,dict(ms=[],tokens=[],counts=counts))
            if row['counts'] != counts:
                raise ValueError((key,mode,counts))
            if n:
                row['ms'].append(round(elapsed,3))
                row['tokens'].append(len(encoder.encode_ordinary(raw)))
    if rows['summary']['counts'] != rows['after']['counts']:
        raise ValueError(key)
    for row in rows.values():
        row['median_ms'] = statistics.median(row['ms'])
        row['median_tokens'] = statistics.median(row['tokens'])
expected = [(8,0,0),(8,4,0),(10,4,0),(6,0,1),(1,5,0)]
for (key,rows), counts in zip(data.items(),expected,strict=True):
    actual = rows['after']['counts']
    if actual['unknown'] or tuple(actual[k] for k in ('rejected','survived','equivalent')) != counts:
        raise ValueError((key,actual))
print(json.dumps(data,indent=2))
