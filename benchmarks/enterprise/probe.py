"""Fixed context workload. Compare exact responses before timing derived views."""
from pathlib import Path
import json
import statistics
import subprocess as sp
import sys
import time
import tiktoken

ENC = tiktoken.get_encoding('o200k_base')
N = 15


def measure(label, action, check):
    times, tokens = [], []
    for i in range(N+1):
        start = time.perf_counter_ns()
        out = action()
        ms = (time.perf_counter_ns()-start)/1e6
        if not check(json.loads(out)):
            raise ValueError(out)
        if i:
            times.append(round(ms, 4))
            tokens.append(len(ENC.encode_ordinary(out)))
    print(json.dumps(dict(case=label, median_ms=statistics.median(times),
                          tokens=statistics.median(tokens), ms=times)), flush=True)


def main(binary, stage):
    path = Path('build/probe.apl')
    path.write_text(''.join(f'fn rule{i}() -> Int {{ return {i} }}\n' for i in range(1000))+
                    'context { req "PAY-100" intent "Payroll deduction" }\n'
                    'fn deduct() -> Int { return rule256() }\nfn main() -> Int { return deduct() }\n')
    def cold(name='deduct'):
        return sp.check_output([binary,'card',path,name,'impl'], text=True)
    original = json.loads(cold())
    measure('fresh', cold, lambda card: card == original)
    if stage == 'base':
        return
    with sp.Popen([binary,'session',path], text=True, stdin=sp.PIPE,stdout=sp.PIPE) as worker:
        def ask(line):
            worker.stdin.write(line+'\n')
            worker.stdin.flush()
            return worker.stdout.readline()
        measure('session', lambda: ask('card deduct impl'), lambda card: card == original)
        names = ['deduct','rule256','main']
        def separate():
            return '['+','.join(ask('card '+name+' impl').strip() for name in names)+']'
        measure('separate', separate, lambda cards: len(cards)==3 and cards[0]==original)
        if stage != 'session':
            measure('focus', lambda: ask('focus PAY-100'), lambda r:
                    r['cards']['deduct']['code']==original['code'] and set(r['cards'])=={'deduct','main','rule256'})
            ask('delta PAY-100')
            measure('delta', lambda: ask('delta PAY-100'), lambda r: r=={'unchanged':True})
            for i in range(3):
                path.write_text(path.read_text().replace(f'return {256+i} }}',f'return {257+i} }}',1))
                changed=json.loads(ask('delta PAY-100'))
                if set(changed['cards']) != {'rule256'}:
                    raise ValueError(changed)
        ask('quit')


if __name__=='__main__':
    main(*sys.argv[1:])
