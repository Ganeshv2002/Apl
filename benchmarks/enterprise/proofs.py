"""Alternate proof-session binaries on identical edits and compare witnesses."""
import json
from pathlib import Path
import statistics
import subprocess as sp
import sys
import time
import tiktoken


def run(binaries):
    path = Path('build/proof-probe.apl')
    template = ''.join(f'fn rule{i}() -> Int {{ return {i} }}\n' for i in range(2500))
    template += ('fn fee() -> Int { return VALUE }\n'
                 'fn bill() -> Int { return fee() }\n'
                 'fn main() -> Int { ensures result >= 0 return bill() }\n')
    workers = [sp.Popen([b, 'session', path], text=True, stdin=sp.PIPE, stdout=sp.PIPE)
               for b in binaries]
    times = [[] for _ in workers]
    try:
        for n in range(18):
            path.write_text(template.replace('VALUE',str(n)))
            reports = []
            for i in list(range(len(workers)))[::1 if n%2 else -1]:
                p = workers[i]
                start = time.perf_counter_ns()
                p.stdin.write('check\n')
                p.stdin.flush()
                report = p.stdout.readline()
                elapsed = (time.perf_counter_ns()-start)/1e6
                reports.append(report)
                if n >= 2:
                    times[i].append(round(elapsed,4))
                verified = json.loads(report)['verified']
                if n and verified != ['fee','bill','main']:
                    raise ValueError(verified)
            if len(set(reports)) != 1:
                raise ValueError('Proof report drift')
        path.write_text(template.replace('VALUE','1 / 0'))
        for i,p in enumerate(workers):
            p.stdin.write('check\n')
            p.stdin.flush()
            failure = p.stdout.readline()
            if json.loads(failure)['diagnostic']['code'] != 'E007':
                raise ValueError(failure)
            print(json.dumps(dict(binary=binaries[i], median_ms=statistics.median(times[i]),
                 samples=times[i], error_tokens=len(tiktoken.get_encoding('o200k_base').encode(failure)))))
    finally:
        for p in workers:
            p.communicate('quit\n')


if __name__=='__main__':
    run(sys.argv[1:])
