"""Run from P0–P2 with a baseline checkout path. Build both build/aplc with -O."""
import json
import os
from pathlib import Path
import statistics
import subprocess as sp
import sys
import tempfile
import time

roots = [Path(sys.argv[1]).resolve(), Path.cwd()]
arms = ['baseline', 'roadmap']
rows = []


def measure(i, case, cmd, env=None, expected=0, keep=False):
    start = time.perf_counter_ns()
    p = sp.run(cmd, cwd=roots[i], capture_output=True, env=env)
    ms = (time.perf_counter_ns()-start)/1e6
    if p.returncode != expected:
        raise RuntimeError((cmd, p.stderr))
    out = (p.stdout if not expected else p.stderr).decode()
    rows.append(dict(arm=arms[i], case=case, ms=ms, output=out if keep else None))
    return json.loads(out)


def proofs():
    src = Path('examples/functions.apl').read_text()
    extra = ''.join(f'fn other{i}(x: Int) -> Int {{ requires x >= 0 return x / 3 }}\n' for i in range(8))
    with tempfile.TemporaryDirectory() as d:
        home = Path(d)
        for n in range(-1, 12):
            updated = extra + src.replace('pay / 20', f'pay / {22+n}')
            for case, code, targets in [('leaf',updated,['savings','capped','main']),
                                        ('unchanged',updated,[]),
                                        ('main',updated.replace('10000\n','10001\n'),['main'])]:
                for i in [n%2,1-n%2]:
                    path = home/f'{i}.apl'
                    path.write_text(code)
                    for mode in ['check','cached'][::1 if n%2 else -1]:
                        result = measure(i, case+'/'+mode, ['build/aplc',mode,path],dict(os.environ, HOME=d))
                        assert result['status']=='proved'
                        if n < 0:
                            rows.pop()
                        elif mode=='cached':
                            assert result['verified']==targets


def lookups():
    for file in sorted(Path('examples').glob('*.apl')):
        assert file.read_bytes()==(roots[0]/file).read_bytes()
        snapshot = json.loads(sp.check_output(['build/aplc','context',file]))
        for fn in snapshot.get('functions',[snapshot]):
            symbol = fn['symbol']
            for level in [0,1,2,3,4]:
                answers = {}
                for i in [level%2,1-level%2]:
                    tool = 'tools/workflow.py' if i else 'tools/agent.py'
                    flags = ['--level',str(level)] if i else []
                    answers[i] = measure(i, 'L'+str(level), [sys.executable,tool,'context',file,symbol,*flags],keep=True)
                old,new = answers[0],answers[1]
                assert new['level']==level
                keys = ['symbol','line']
                if level>=1:
                    keys += ['signature']
                    assert old['authored']==new['context']
                if level>=2:
                    keys += ['contracts','effects']
                if level>=3:
                    keys += ['calls','callers','recheck']
                assert all(old[k]==new[k] for k in keys)


if __name__ == '__main__':
    proofs()
    lookups()
    Path('build/workflow-raw.json').write_text(json.dumps(rows))


def summarize():
    import tiktoken
    encoding = tiktoken.get_encoding('o200k_base')
    for row in rows:
        out = row.pop('output')
        if out:
            row['tokens'] = len(encoding.encode(out))
    summary = {}
    for case in sorted(set(row['case'] for row in rows)):
        summary[case] = {}
        for arm in arms:
            selected = [r for r in rows if r['case']==case and r['arm']==arm]
            entry = dict(n=len(selected), median_ms=round(statistics.median(r['ms'] for r in selected),3))
            if 'tokens' in selected[0]:
                entry['total_response_tokens'] = sum(r['tokens'] for r in selected)
            summary[case][arm] = entry
    report = dict(baseline='34b5c71',roadmap='80c96a1',encoding=encoding.name,
                  tiktoken=tiktoken.__version__,summary=summary,samples=rows)
    Path('build/workflow-results.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(summary,indent=1))


if __name__ == '__main__':
    summarize()
