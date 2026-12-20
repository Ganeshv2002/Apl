"""Native solver agreement and opt-in gate costs. Requires cvc5 in PATH."""
import json
import statistics
import subprocess
import sys
import time
import tiktoken

before, current = sys.argv[1:]
enc = tiktoken.get_encoding('o200k_base')
counts = {}
for example in ('functions','invoice','batch','domains/contribution','ratio'):
    source = 'examples/'+example+'.apl'
    result = json.loads(subprocess.check_output([current,'double-check',source]))
    scripts = json.loads(subprocess.check_output([current,'smt',source]))
    count = sum(len(s['expected']) for s in scripts['sessions'])
    if count != result['queries'] or result['status'] != 'proved':
        raise ValueError(result)
    counts[example] = count

source = 'examples/domains/contribution.apl'
jobs = {'previous':[before,'check',source], 'exact':[current,'check',source],
        'bounds':[current,'bounds',source,'BasisPoints','0','10000'],
        'double':[current,'double-check',source]}
data = {k:dict(ms=[]) for k in jobs}
for i in range(8):
    for key in list(jobs)[::1 if i%2 else -1]:
        start = time.perf_counter_ns()
        raw = subprocess.check_output(jobs[key],text=True)
        elapsed = (time.perf_counter_ns()-start)/1e6
        if json.loads(raw)['status'] != 'proved':
            raise ValueError(raw)
        if i:
            data[key]['ms'].append(round(elapsed,3))
            data[key]['tokens'] = len(enc.encode_ordinary(raw))
for row in data.values():
    row['median_ms'] = statistics.median(row['ms'])
print(json.dumps(dict(queries=counts,timing=data),indent=2))
