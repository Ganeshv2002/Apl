"""Compare the actual emitted invoice helper with a handwritten Rust method."""
import json
from pathlib import Path
import random
import statistics
import subprocess as sp
import time

out = Path("build/records")
out.mkdir(parents=True, exist_ok=True)
compiler = out/"aplc"
sp.run(["rustc","--edition=2021","-O","compiler/aplc.rs","-o",compiler],check=True)
src = Path("examples/invoice.apl")
sp.run([compiler,"check",src],check=True)
generated = sp.check_output([compiler,"emit-rust",src],text=True)
helper, main = generated.split("fn main() {")
assert helper.startswith("fn apl_due(") and "apl_due(" in main
arms = {
    "apl": ("#[inline(never)]\n"+helper, "apl_due(a,b)"),
    "rust": (Path("benchmarks/invoice.rs").read_text(), "Invoice{subtotal:a,credit:b}.due()"),
}
host = """
use std::{hint::black_box, time::Instant};
fn main() {
    let rows: Vec<(i64,i64)> = (0..1000000i64)
        .map(|i| ((i*7919)%1000000, (i*3001)%1000000)).collect();
    for &(a,b) in &rows { assert_eq!(CALL, (a-b).max(0)); }
    for pass in 0..6 {
        let start=Instant::now();
        for &(a,b) in black_box(&rows) { black_box(CALL); }
        if pass==0 { continue; }
        println!("{}",start.elapsed().as_nanos() as f64/rows.len() as f64);
    }
}
"""
for arm,(body,call) in arms.items():
    sp.run(["rustc","--edition=2021","-O","-","-o",out/arm],
           input=body+host.replace("CALL",call),text=True,check=True)

samples = {a:[] for a in arms}
for i in range(-2,40):
    for arm in list(arms)[::1 if i%2==0 else -1]:
        values = list(map(float,sp.check_output([out/arm],text=True).splitlines()))
        assert len(values)==5
        if i>=0:
            samples[arm].append(statistics.median(values))

def delta(pairs):
    a,b = map(statistics.median, zip(*pairs))
    return 100*(a/b-1)

rng = random.Random(2026)
pairs = list(zip(*samples.values()))
boots = sorted(delta(rng.choices(pairs,k=len(pairs))) for _ in range(5000))
summary = dict(ns_per_row={k:statistics.median(v) for k,v in samples.items()},
               delta_pct=delta(pairs),interval_pct=[boots[125],boots[4874]])
print(summary,flush=True)

# Fresh processes, verified builds, output validation outside the timer.
fixtures = dict(invoice=900,ratio=0,batch=60,parallel=600,functions=500,safe_payroll=400)
times = {k:dict(check_ms=[],build_ms=[]) for k in fixtures}
for i in range(-1,12):
    for key in list(fixtures)[::1 if i%2==0 else -1]:
        for cmd in ['check','build']:
            binary = out/key
            args = [compiler,cmd,Path('examples')/(key+'.apl')]
            if cmd=='build':
                args += ['-o',binary]
            start = time.perf_counter_ns()
            result = sp.check_output(args)
            elapsed = (time.perf_counter_ns()-start)/1e6
            if cmd=='build':
                assert int(sp.check_output([binary]))==fixtures[key]
            else:
                assert json.loads(result)['status']=='proved'
            if i>=0:
                times[key][cmd+'_ms'].append(elapsed)
medians = {k:{metric:statistics.median(data) for metric,data in v.items()} for k,v in times.items()}
print(medians)
report = dict(rustc=sp.check_output(['rustc','-Vv'],text=True),summary=summary,
              samples=samples,medians=medians,timings=times)
(out/'results.json').write_text(json.dumps(report,indent=2)+'\n')
