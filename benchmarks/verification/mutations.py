"""Use the prior Python agent and compiler, then the new native compiler."""
import json
import statistics
import subprocess
import sys
import time

import tiktoken

old_agent, before, current = sys.argv[1:]
encoder = tiktoken.get_encoding('o200k_base')
file = 'examples/functions.apl'
jobs = {
    'python': [sys.executable,old_agent,'--compiler',before,'audit',file,'savings'],
    'native': [current,'audit',file,'savings'],
    'weak': [current,'mutate',file,'savings'],
    'strong': [current,'mutate','examples/invoice.apl','due'],
}
data = {k:dict(ms=[],tokens=[]) for k in jobs}
for i in range(8):
    parity = []
    for key in list(jobs)[::1 if i%2 else -1]:
        start = time.perf_counter_ns()
        raw = subprocess.check_output(jobs[key],text=True)
        elapsed = (time.perf_counter_ns()-start)/1e6
        report = json.loads(raw)
        row = data[key]
        if i:
            row['ms'].append(round(elapsed,3))
            row['tokens'].append(len(encoder.encode_ordinary(raw)))
        if key in ('native','python'):
            parity.append((report['verdict'],report['suggestions'],
                           [(p['alternative'],p['status']) for p in report['probes']]))
            row['verdict'] = report['verdict']
        else:
            if report['gate'] != (key=='strong') or report['unknown']:
                raise ValueError(report)
            row.update({k:report[k] for k in ('rejected','survived','equivalent','score')})
    if parity[0] != parity[1]:
        raise ValueError(parity)
for row in data.values():
    row['median_ms'] = statistics.median(row['ms'])
    row['median_tokens'] = statistics.median(row['tokens'])
print(json.dumps(data,indent=2))
