"""Isolate fresh builds and payroll calls. Run after benchmarks/run.py."""
import json
import random
import statistics
import subprocess as sp
import time
from pathlib import Path

out = Path("build/compare")
samples = {}
arms = ["apl", "rust"]
commands = [
    [out/"aplc", "build", "examples/payroll.apl", "-o", out/"apl"],
    ["rustc", "--edition=2021", "-O", "benchmarks/reference.rs", "-o", out/"rust"]
]
for arm in arms:
    kernel=(out/(arm+".rs")).read_text().split("fn row(")[0]
    test=kernel+"""
fn main() {
    assert_eq!(payroll(10005,500,400),400);
    for _ in 0..1000000 {black_box(payroll(black_box(10005),black_box(500),black_box(400)));}
    let start=Instant::now();
    for _ in 0..20000000 {black_box(payroll(black_box(10005),black_box(500),black_box(400)));}
    println!("{}",start.elapsed().as_nanos() as f64/20000000.);
}
"""
    sp.run(["rustc","--edition=2021","-O","-A","unused-imports","-","-o",out/(arm+"-call")],input=test,text=True,check=True)

for key, count in [("build_ms",120), ("call_ns",100)]:
    samples[key] = {a: [] for a in arms}
    for i in range(-4,count):
        for j in ([0,1] if i%2==0 else [1,0]):
            arm=arms[j]
            if key=="build_ms":
                t=time.perf_counter_ns()
                sp.run(commands[j], check=True)
                v=(time.perf_counter_ns()-t)/1e6
                assert sp.check_output([out/arm]) == b"400\n"
            else:
                v=float(sp.check_output([out/(arm+"-call")]).strip())
            if i>=0:
                samples[key][arm].append(v)
    print(key, [statistics.median(x) for x in samples[key].values()], flush=True)

def summary(series):
    rng=random.Random(7)
    pairs=list(zip(series["apl"],series["rust"]))
    def ratio(rows):
        a,b=map(statistics.median,zip(*rows))
        return 100*(a/b-1)
    changes=sorted(ratio(rng.choices(pairs,k=len(pairs))) for _ in range(5000))
    return dict(medians={k:statistics.median(v) for k,v in series.items()},
                delta_pct=ratio(pairs),interval_pct=[changes[125],changes[4874]])
report=dict(rustc=sp.check_output(["rustc","-Vv"],text=True),samples=samples,
            summary={k:summary(s) for k,s in samples.items()})
(out/"focus.json").write_text(json.dumps(report,indent=2)+"\n")
print(report["summary"])
