"""Paired full-source benchmark. Verify source, graph, effects and revision."""
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import time

import tiktoken


def validate(card, full):
    symbol = full['symbol']
    checks = [
        card['code'] == full['code'],
        card['revision'] == hashlib.sha256(Path(full['file']).read_bytes()).hexdigest(),
        card.get('context', {}) == full['context'],
        card.get('dependencies', full['calls']) == full['dependencies'],
        card.get('recheck', sorted([symbol]+full['callers'])) == full['recheck'],
        all(card.get(k, []) == full[k] for k in ('effects', 'calls', 'callers')),
    ]
    if not all(checks):
        raise ValueError((symbol, checks))


def main():
    encoding = tiktoken.get_encoding('o200k_base')
    rows = []
    for row in json.loads(Path('build/workflow-raw.json').read_text()):
        if row['arm'] != 'roadmap' or row['case'] != 'L4':
            continue
        full = json.loads(row['output'])
        cmd = ['build/aplc', 'card', full['file'], full['symbol']]
        for i in range(8):
            for mode in ['4', 'impl'][::1 if i%2 else -1]:
                start = time.perf_counter_ns()
                out = subprocess.check_output(cmd+[mode])
                ms = (time.perf_counter_ns()-start)/1e6
                card = json.loads(out)
                if mode == 'impl':
                    validate(card, full)
                elif card != full:
                    raise ValueError(cmd)
                rows.append(dict(symbol=full['symbol'], file=full['file'], mode=mode,
                                 ms=ms, tokens=len(encoding.encode_ordinary(out.decode()))))
    for mode in ['4', 'impl']:
        samples = [r for r in rows if r['mode'] == mode]
        if len(samples) != 112:
            raise ValueError(len(samples))
        print(mode, sum(r['tokens'] for r in samples)/8, statistics.median(r['ms'] for r in samples))
    Path('build/implementation.json').write_text(json.dumps(rows, indent=2)+'\n')


if __name__ == '__main__':
    main()
