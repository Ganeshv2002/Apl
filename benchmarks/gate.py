"""Compare previous compile/run against the native proof gate, alternating order."""
import json
from pathlib import Path
import subprocess as sp
from statistics import median
from time import perf_counter_ns

out=Path('build/gate')
out.mkdir(exist_ok=True,parents=True)
new=out/'new'
old=out/'old'
sp.run(['rustc','--edition=2021','-O','compiler/aplc.rs','-o',new],check=True)
s=Path('examples/payroll.apl').read_text()
bad=out/'bad.apl'
bad.write_text(s.replace('let rate = 500','let rate = 10001'))
safe=Path('examples/safe_payroll.apl')
unsafe=out/'input.apl'
unsafe.write_text(s.replace('    let ', '    input '))
plain=out/'plain.apl'
plain.write_text(safe.read_text().replace('    input ','    let '))
dest=out/'output'
def trial(case):
    start=perf_counter_ns()
    run=lambda args:sp.run(args,capture_output=True,timeout=10)
    if case=='old_failure':
        assert run([old,'build',bad,'-o',dest]).returncode==0
        r=run([dest])
        assert r.returncode and b'E011' in r.stderr
    elif case=='new_failure':
        r=run([new,'build',bad,'-o',dest])
        assert r.returncode and b'E011' in r.stderr
    elif case=='unsafe_check':
        r=run([new,'check',unsafe])
        assert r.returncode and b'E017' in r.stderr
    elif case=='safe_check':
        assert run([new,'check',safe]).returncode==0
    else:
        cmd,src={'old_safe_build':(old,plain),'new_safe_build':(new,safe),'new_fixed_build':(new,plain)}[case]
        assert run([cmd,'build',src,'-o',dest]).returncode==0
    elapsed=(perf_counter_ns()-start)/1e6
    if case.endswith('build'):
        assert sp.check_output([dest])==b'400\n'
    return elapsed

samples={k:[] for k in ['old_failure','new_failure','unsafe_check','safe_check','old_safe_build','new_safe_build','new_fixed_build']}
for i in range(-2,24):
    for case in list(samples)[::1 if i%2==0 else -1]:
        v=trial(case)
        if i>=0:
            samples[case].append(v)
summary={k:median(v) for k,v in samples.items()}
print(summary)
(out/'timings.json').write_text(json.dumps(dict(unit='ms',medians=summary,samples=samples),indent=2)+'\n')
