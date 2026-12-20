"""Measure the actual CLI cost of replaying a note across cold processes."""
import json
import os
import statistics
import subprocess as sp
import sys
import tempfile
import time
import tiktoken


def main():
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home)
        source = 'examples/functions.apl'
        full = ['build/aplc','focus',source,'savings']
        recall = [sys.executable,'tools/knowledge.py',source,'pay']
        enc = tiktoken.get_encoding('o200k_base')
        note = 'savings computes pay / 20. capped applies the limit.'
        sp.check_call(recall+['--remember','savings',note],env=env,stdout=sp.DEVNULL)
        for cmd in [full,recall]:
            ms = []
            for _ in range(15):
                start = time.perf_counter_ns()
                out = sp.check_output(cmd,env=env,text=True)
                ms.append(round((time.perf_counter_ns()-start)/1e6,4))
                result = json.loads(out)
                if cmd==full and not result['cards'] or cmd==recall and result['untrusted_note']!=note:
                    raise ValueError(out)
            print(json.dumps(dict(command=cmd[1],ms=ms,median=statistics.median(ms),
                                  tokens=len(enc.encode_ordinary(out)))))


if __name__=='__main__':
    main()
