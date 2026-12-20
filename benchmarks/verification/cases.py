"""Compare verified binary acceptance and test-backed mutation on a fixed edit."""
import json
from pathlib import Path
import statistics
import subprocess as sp
import sys
import tempfile
import time

import tiktoken

before, current = sys.argv[1:]
encoder = tiktoken.get_encoding('o200k_base')
file = Path('examples/functions.apl')
examples = Path('examples/verification/payroll.cases')
cases = [line.split(' => ') for line in examples.read_text().splitlines()]
if len(cases) != 6 or file.read_text().count('pay / 20') != 1:
    raise ValueError('Fixture drift')
rows = {key:dict(ms=[],tokens=[]) for key in
        ('previous_binary','native_binary','previous_mutate','mutate','with_cases')}

with tempfile.TemporaryDirectory(dir='build') as tmp:
    source = Path(tmp)/'edited.apl'
    binary = Path(tmp)/'test'
    edit = file.read_text().replace('pay / 20','(pay / 10) / 2')
    for n in range(8):
        for key in list(rows)[::1 if n%2 else -1]:
            start = time.perf_counter_ns()
            if key.endswith('binary'):
                source.write_text(edit)
                if key == 'previous_binary':
                    raw = sp.check_output([before,'build',source,'-o',binary],text=True)
                    for arg, expected in cases:
                        result = sp.run([binary,arg],capture_output=True,text=True,check=True)
                        if result.stderr or result.stdout != expected+'\n':
                            raise ValueError(result)
                    if json.loads(raw)['status'] != 'proved':
                        raise ValueError(raw)
                else:
                    raw = sp.check_output([current,'test-binary',source,examples],text=True)
                    if json.loads(raw) != dict(status='passed',symbol='main',cases=6,binary=True):
                        raise ValueError(raw)
            else:
                compiler = before if key == 'previous_mutate' else current
                extra = ['examples/verification/savings.cases'] if key == 'with_cases' else []
                raw = sp.check_output([compiler,'mutate',file,'savings',*extra],text=True)
                report = json.loads(raw)
                if (report['survived'],report.get('killed_by_test',0),report['unknown']) != (
                        (0,5,0) if extra else (5,0,0)):
                    raise ValueError(raw)
            elapsed = (time.perf_counter_ns()-start)/1e6
            if n:
                rows[key]['ms'].append(round(elapsed,3))
                rows[key]['tokens'].append(len(encoder.encode_ordinary(raw)))
for row in rows.values():
    row['median_ms'] = statistics.median(row['ms'])
    row['median_tokens'] = statistics.median(row['tokens'])
print(json.dumps(rows,indent=2))
