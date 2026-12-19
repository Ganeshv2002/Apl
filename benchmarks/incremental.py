"""Exercise the public session protocol and compare every edit to a clean proof."""
from pathlib import Path
from time import perf_counter_ns
from statistics import median
import json
import random
import subprocess
import tempfile

out = Path('build/incremental')
out.mkdir(exist_ok=True, parents=True)
compiler = out/'aplc'
subprocess.run(['rustc','--edition=2021','-O','compiler/aplc.rs','-o',compiler],check=True)


def measure(proc, command):
    start = perf_counter_ns()
    print(command,file=proc.stdin,flush=True)
    result = proc.stdout.readline()
    elapsed = (perf_counter_ns()-start)/1e6
    return json.loads(result),elapsed


def session(path):
    return subprocess.Popen([compiler,'session',path],stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE,text=True)


def outcome(r):
    if r['status']=='proved':
        return 'proved'
    d = r['diagnostic']
    return d['code'],d['line'],d['column']


def timing(path):
    base=Path('examples/functions.apl').read_text()
    main=base.index('fn main')
    # Helpers are individually proved, including the eight unchanged ones.
    helpers=''.join(f'fn tax{i}(x: Int) -> Int {{ requires x >= 0 ensures result >= 0 return x / {i+2} }}\n'
                    for i in range(8))
    src=base[:main]+helpers+base[main:]
    data=[]
    with session(path) as fast, session(path) as full:
        path.write_text(src)
        for proc in (fast,full):
            assert measure(proc,'check')[0]['status']=='proved'
        for i in range(12):
            current=src.replace('pay / 20',f'pay / {21+i}')
            for kind,code,expected in [
                ('leaf',current, ['savings','capped','main']),
                ('unchanged',current,[]),
                ('main',current.replace('10000\n','10001\n'),['main'])]:
                path.write_text(code)
                order=[(fast,'check'),(full,'clean')]
                if i%2:
                    order.reverse()
                pair={cmd:measure(p,cmd) for p,cmd in order}
                inc,t=pair['check']
                clean,c=pair['clean']
                assert inc['status']==clean['status']=='proved'
                assert inc['verified']==expected and len(clean['verified'])==12
                data.append(dict(edit=kind,incremental_ms=t,clean_ms=c,verified=expected))
            # Restore main without changing the next round's leaf change.
            path.write_text(current)
            assert measure(fast,'check')[0]['status']=='proved'
        for p in (fast,full):
            print('quit',file=p.stdin,flush=True)
    return data


def differential(path):
    rng=random.Random(3701)
    src=Path('examples/functions.apl').read_text()
    cases=[src,src.replace('pay / 20','pay / 10'),src.replace('pay / 20','pay + 1'),
           src.replace('pay >= 0','pay > 0',1),src.replace('premium(pay)','missing(pay)'),
           src.replace('pay / 20','pay / 0'),src.replace('pay / 20','pay / 20 // noise'),
           src.replace('capped(pay, 400)','savings(pay)'),src.replace('input pay','let pay'),
           src.replace('savings(pay)','savings(0)'),src[:-4],
           src.replace('requires pay <= 1000000','requires pay <= 100000')]
    order=list(range(len(cases)))*8+[0,1,2,3]
    rng.shuffle(order)
    errors=0
    with session(path) as fast, session(path) as full:
        for i in order:
            path.write_text(cases[i])
            a=measure(fast,'check')[0]
            b=measure(full,'clean')[0]
            assert outcome(a)==outcome(b),(i,a,b)
            errors+=a['status']=='error'
        for p in (fast,full):
            print('quit',file=p.stdin,flush=True)
    return dict(edits=len(order),rejections=errors,disagreements=0,seed=3701)


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        path=Path(tmp)/'bench.apl'
        data=timing(path)
        summary={k:{field:median(d[field] for d in data if d['edit']==k)
                    for field in ['clean_ms','incremental_ms']} for k in ('leaf','main','unchanged')}
        print(summary,flush=True)
        checks=differential(path)
        print(checks)
        (out/'results.json').write_text(json.dumps(dict(summary=summary,checks=checks,samples=data,
            compiler=subprocess.check_output(['rustc','--version'],text=True).strip()),indent=2)+'\n')
