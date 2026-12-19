"""Fresh-process comparison of clean checks with persistent proof reuse."""
from pathlib import Path
import os
import json
import subprocess as sp
import tempfile
from statistics import median
from time import perf_counter_ns


def trial():
    src=Path('examples/functions.apl').read_text()
    extra=''.join(f'fn other{i}(x: Int) -> Int {{ requires x >= 0 return x / 3 }}\n' for i in range(8))
    result={k:{'check':[],'cached':[]} for k in ['leaf','unchanged','main']}
    with tempfile.TemporaryDirectory(dir='build') as tmp:
        path=Path(tmp)/'reuse.apl'
        env=dict(os.environ,HOME=str(Path(tmp).resolve()))
        for i in range(-1,12):
            updated=extra+src.replace('pay / 20',f'pay / {22+i}')
            for edit,code,expected in [
                ('leaf',updated,['savings','capped','main']),
                ('unchanged',updated,[]),
                ('main',updated.replace('10000\n','10001\n'),['main'])]:
                path.write_text(code)
                for command in ['check','cached'][::1 if i%2 else -1]:
                    start=perf_counter_ns()
                    output=sp.check_output(['build/aplc',command,path],env=env)
                    elapsed=(perf_counter_ns()-start)/1e6
                    report=json.loads(output)
                    if report.get('status')!='proved':
                        raise ValueError(report)
                    if i>=0:
                        if command=='cached' and report['verified']!=expected:
                            raise ValueError(report)
                        result[edit][command].append(elapsed)
    return result


if __name__=='__main__':
    result=trial()
    summary={k:{c:median(v) for c,v in rows.items()} for k,rows in result.items()}
    Path('build/reuse.json').write_text(json.dumps(dict(samples_ms=result,medians_ms=summary),indent=2)+'\n')
    print(summary)
