"""Run from repository root on Linux with python3 and rustc on PATH."""
from pathlib import Path
import json
from statistics import median
import subprocess as sp
import sys
import time

out = Path('build/compare')
out.mkdir(parents=True, exist_ok=True)
compiler=out/'aplc'
sp.run(['rustc','--edition=2021','-O','compiler/aplc.rs','-o',compiler],check=True)
emit = [compiler,'emit-rust','examples/payroll.apl']
arms = ['apl','rust']
sources = dict(apl=sp.check_output(emit,text=True),rust=Path('benchmarks/reference.rs').read_text())
host = Path('benchmarks/host.rs').read_text()
samples={}

def measure(metric,arm,value):
    samples.setdefault(metric,{'apl':[], 'rust':[]})[arm].append(value)

def compile_rust(src, binary):
    sp.run(['rustc','--edition=2021','-O','-','-o',binary],input=src,text=True,check=True)

for arm,src in sources.items():
    name = 'v_result' if arm=='apl' else 'result'
    body=src.splitlines()
    assert body[4].strip().startswith('if') and name in body[-2]
    fn = '#[inline(never)]\n#[no_mangle]\npub fn payroll(pay:i64,rate:i64,cap:i64)->i64 {\n'
    if arm=='apl':
        fn += 'let (v_pay,v_rate,v_cap)=(pay,rate,cap);\n'
    fn+='\n'.join(body[4:-2])+'\n'+name+'\n}'
    harness=host.replace('// KERNEL',fn)
    (out/(arm+'.rs')).write_text(harness)
    compile_rust(harness, out/(arm+'-host'))
    compile_rust(src,out/arm)
    measure('binary_bytes',arm,(out/arm).stat().st_size)

for metric,n in [('build_ms',16),('launch_ms',200),('host',24)]:
    for i in range(-2,n):
        for arm in arms[::1 if i%2==0 else -1]:
            start=time.perf_counter_ns()
            if metric=='build_ms':
                if arm=='apl':
                    sp.run([compiler,'build','examples/payroll.apl','-o',out/arm],check=True)
                else:
                    sp.run(['rustc','--edition=2021','-O','benchmarks/reference.rs','-o',out/arm],check=True)
            elif metric=='launch_ms':
                assert sp.check_output([out/arm])==b'400\n'
            else:
                report=sp.check_output([out/(arm+'-host')],text=True,timeout=30)
                if i>=0:
                    for line in report.splitlines():
                        k,v=line.split()
                        measure(k,arm,float(v))
                continue
            if i>=0:
                measure(metric,arm,(time.perf_counter_ns()-start)/1e6)
report={'rustc':sp.check_output(['rustc','-Vv'],text=True),'samples':samples}
(out/'results.json').write_text(json.dumps(report,indent=2)+'\n')
for metric,series in samples.items():
    a,b=map(median,series.values())
    print(metric,len(series['apl']),round(a,5),round(b,5),round((a/b-1)*100,2))
