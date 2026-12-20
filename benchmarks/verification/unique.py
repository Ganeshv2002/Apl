"""Compare distinct contract checks. These commands answer different questions."""
import json
import statistics
import subprocess as sp
import sys
import time

import tiktoken

before, current = sys.argv[1:]
enc = tiktoken.get_encoding('o200k_base')
data = {}
for file, symbol, status in [('verification/ambiguous','fee','ambiguous'),
                             ('functions','savings','ambiguous'), ('invoice','due','unique')]:
    source = 'examples/'+file+'.apl'
    jobs = {'before':[before,'check',source], 'check':[current,'check',source],
            'mutations':[current,'mutation-summary',source,symbol],
            'unique':[current,'unique',source,symbol]}
    rows = data[symbol] = {name:dict(ms=[],tokens=[]) for name in jobs}
    for n in range(8):
        for key in list(jobs)[::1 if n%2 else -1]:
            start = time.perf_counter_ns()
            p = sp.run(jobs[key],capture_output=True,text=True)
            elapsed = (time.perf_counter_ns()-start)/1e6
            raw = p.stderr if p.returncode else p.stdout
            report = json.loads(raw)
            if key == 'unique':
                if (report['status'],p.returncode) != (status,int(status=='ambiguous')):
                    raise ValueError(report)
            elif key == 'mutations':
                if p.returncode or report['gate'] != (symbol!='savings'):
                    raise ValueError(report)
            elif p.returncode or report['status']!='proved':
                raise ValueError(report)
            row = rows[key]
            if n:
                row['ms'].append(round(elapsed,3))
                row['tokens'].append(len(enc.encode_ordinary(raw)))
            row['outcome'] = report.get('status',report.get('gate'))
    for row in rows.values():
        row['median_ms']=statistics.median(row['ms'])
        row['median_tokens']=statistics.median(row['tokens'])
print(json.dumps(data,indent=2))
