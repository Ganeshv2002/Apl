"""Compare eight individual span queries to a batch on each snapshot."""
import json
from pathlib import Path
import statistics
import subprocess as sp
import sys
import time
import tiktoken

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tools.agent import call, candidate


def bench(before, after):
    src = ''.join(f'fn f{i}() -> Int {{ return {i} }}\n' for i in range(8))
    src = (src+'fn main() -> Int { return f0() }').encode()
    changes = {f'f{i}':str(100+i) for i in range(8)}
    result = src
    for i in range(8):
        result = result.replace(f'return {i} }}'.encode(), f'return {100+i} }}'.encode())

    def individual():
        spans = {k:call(before,'deps',src,k)['return_bytes'] for k in changes}
        data = src
        for k,(a,b) in reversed(list(spans.items())):
            data = data[:a]+changes[k].encode()+data[b:]
        for k in changes:
            a,b = call(before,'deps',data,k)['return_bytes']
            if data[a:b].decode()!=changes[k]:
                raise ValueError(k)
        return data

    actions = [individual, lambda: candidate(after,src,changes)]
    ms = [[],[]]
    for n in range(12):
        for i in (n%2,1-n%2):
            start = time.perf_counter_ns()
            out = actions[i]()
            elapsed = (time.perf_counter_ns()-start)/1e6
            if out != result:
                raise ValueError('Changed source')
            if n>=2:
                ms[i].append(round(elapsed,4))
    path = Path('build/bad.apl')
    path.write_text('fn main() -> Int { input x = 2 return 10 / x }')
    enc = tiktoken.get_encoding('o200k_base')
    replies = sp.check_output([after,'session',path],input='check\nverify\nquit\n',text=True).splitlines(True)
    full, brief = [json.loads(r)['diagnostic'] for r in replies]
    full.pop('hint')
    if brief != full:
        raise ValueError('Lost diagnostic')
    print(json.dumps(dict(samples_ms=ms,medians_ms=list(map(statistics.median,ms)),
                          diagnostic_tokens=[len(enc.encode_ordinary(r)) for r in replies])))


if __name__=='__main__':
    bench(*sys.argv[1:])
