"""Offline, paired syntax and implementation payload measurements. Run at repo root."""
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import tiktoken

ENC = tiktoken.get_encoding('o200k_base')
FIX = Path('benchmarks/agent/fixtures')
sys.path.insert(0, str(FIX.parent.resolve()))
from grade_sessions import CONTROLS, cases


def tokens(text):
    return len(ENC.encode_ordinary(text))


def variant(source, mode):
    if mode == 'original':
        return source
    # Restricted to adjacent integer bounds in these synthetic fixtures.
    if mode in ('range', 'batch'):
        source = re.sub(r'requires (\w+) >= (\d+)\n    requires \1 <= (\d+)',
                        r'requires \2 <= \1 <= \3', source)
    return re.sub(r'(requires [^\n]+)(?:\n    requires [^\n]+)+',
                  lambda m: m[0].replace('\n    requires ', ' && '), source)


def retrieve(binary, path, names, mode):
    if mode == 'batch':
        return sp.check_output([binary, 'bundle', path, ','.join(names)])
    cards = [sp.check_output([binary, 'card', path, n, 'impl']).strip() for n in names]
    return b'[' + b','.join(cards) + b']\n'


def measure(folder, modes):
    rows = []
    for key, edits in CONTROLS.items():
        original = (FIX / (key+'.apl')).read_text()
        names = re.findall(r'^fn (\w+)', original, re.M)
        for mode, binary in modes.items():
            path = folder / (mode+'.apl')
            path.write_text(variant(original, mode))
        records = {}
        if 'batch' in modes:
            reference = json.loads(retrieve(modes['range'], folder/'range.apl', names, 'range'))
        for i in range(10):
            for mode in list(modes)[::1 if i%2 else -1]:
                path = folder / (mode+'.apl')
                start = perf_counter_ns()
                raw = retrieve(modes[mode], path, names, mode)
                ms = (perf_counter_ns()-start)/1e6
                payload = json.loads(raw)
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if mode == 'batch':
                    cards = [dict(card, revision=payload['revision']) for card in payload['functions']]
                    if cards != reference:
                        raise ValueError('Card mismatch')
                else:
                    cards = payload
                if any(c['revision'] != digest for c in cards):
                    raise ValueError('Stale snapshot')
                if i >= 2:
                    row = records.setdefault(mode, dict(task=key, mode=mode,
                        source=tokens(path.read_text()), response=tokens(raw.decode()), ms=[]))
                    row['ms'].append(ms)
        for mode, row in records.items():
            path = folder / (mode+'.apl')
            path.write_text(path.read_text().replace(*edits[0]))
            exe = folder / 'edited'
            sp.check_output([modes[mode], 'build', path, '-o', exe])
            row['passed'] = 0
            for args, expected in cases(key):
                if sp.check_output([exe, *map(str, args)]) != f'{expected}\n'.encode():
                    raise ValueError((mode, key, args))
                row['passed'] += 1
            rows.append(row)
    return rows


if __name__ == '__main__':
    modes = dict(zip(('original', 'joined', 'range', 'batch'), sys.argv[1:]))
    with TemporaryDirectory(dir='build') as tmp:
        rows = measure(Path(tmp), modes)
    totals = {}
    for mode in modes:
        group = [r for r in rows if r['mode'] == mode]
        totals[mode] = {k: sum(r[k] for r in group) for k in ('source', 'response', 'passed')}
        totals[mode]['median_ms'] = median(map(sum, zip(*(r['ms'] for r in group))))
    print(json.dumps(dict(totals=totals, samples=rows), indent=2))
