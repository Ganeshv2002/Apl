"""Run from repository root. No model calls, network or edits to tracked files."""
import json
import platform
import random
import statistics
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

import tiktoken

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
APLC = ROOT / 'build/aplc'
LANGS = ['apl', 'rs', 'py', 'js']
ENC = tiktoken.get_encoding('o200k_base')
if not __debug__:
    raise RuntimeError('Run with Python assertions enabled')


def expected(amount, member, updated):
    # Independent formulation: net is the ceiling of 90% for members.
    if not 0 <= amount <= 100_000_000 or member not in (0, 1):
        return None
    net = (9 * amount + 9) // 10 if member else amount
    basis = net if updated else amount
    return net + 499 * (basis < 5000)


def cases():
    amounts = [0, 1, 9, 10, 11, 4998, 4999, 5000, 5001, 5500,
               5553, 5554, 5555, 5556, 5559, 5560, 99999999, 100000000]
    rng = random.Random(20261220)
    amounts += rng.sample(range(100_000_000), 32)
    valid = [(a, m) for a in amounts for m in (0, 1)]
    bad = [(-1, 0), (-1, 1), (100000001, 0), (100000001, 1), (5000, -1), (5000, 2)]
    if len(set(valid)) != 100:
        raise RuntimeError('Duplicated input')
    return valid + bad


def prepare(lang, path, source):
    path.write_text(source)
    exe = path.with_suffix('.bin')
    if lang == 'apl':
        build = [APLC, 'build', path, '-o', exe]
    elif lang == 'rs':
        build = ['rustc', '--edition=2021', '-O', path, '-o', exe]
    else:
        return [sys.executable if lang == 'py' else 'node', path]
    sp.run(build, check=True, stdout=sp.PIPE, timeout=60)
    return [exe]


def verify(cmd, args, target):
    p = sp.run([*cmd, *map(str, args)], capture_output=True, text=True, timeout=10)
    if target is None:
        ok = p.returncode > 0 and not p.stdout
    else:
        ok = p.returncode == 0 and p.stdout == f'{target}\n' and not p.stderr
    if not ok:
        raise ValueError((cmd, args, target, p.returncode, p.stdout, p.stderr))


def benchmark(tmp):
    inputs = cases()
    records = {}
    sources = {}
    for lang in LANGS:
        new = (HERE / f'checkout.{lang}').read_text()
        if new.count('net >= 5000') != 1:
            raise ValueError('Expected exactly one threshold edit')
        old = new.replace('net >= 5000', 'subtotal >= 5000')
        sources[lang] = (old, new)
        row = records[lang] = dict(source_tokens=[], passed=[], edit_to_output_ms=[], launch_ms=[])
        for updated, source in enumerate((old, new)):
            row['source_tokens'].append(len(ENC.encode_ordinary(source)))
            cmd = prepare(lang, tmp / f'checkout.{lang}', source)
            passed = 0
            for args in inputs:
                verify(cmd, args, expected(*args, updated))
                passed += 1
            row['passed'].append(passed)

    # One discarded warmup, then three complete rotations of starting order.
    for trial in range(-1, 12):
        order = LANGS[trial % 4:] + LANGS[:trial % 4]
        for lang in order:
            path = tmp / f'checkout.{lang}'
            old, new = sources[lang]
            path.write_text(old)
            path.with_suffix('.bin').unlink(missing_ok=True)
            start = time.perf_counter_ns()
            cmd = prepare(lang, path, new)
            verify(cmd, (5500, 1), 5449)
            middle = time.perf_counter_ns()
            verify(cmd, (5500, 1), 5449)
            end = time.perf_counter_ns()
            if trial >= 0:
                records[lang]['edit_to_output_ms'].append(round((middle-start)/1e6, 4))
                records[lang]['launch_ms'].append(round((end-middle)/1e6, 4))
    for row in records.values():
        for key in ('edit_to_output_ms', 'launch_ms'):
            row['median_'+key] = statistics.median(row[key])
    return dict(platform=platform.machine(), system=platform.system(), python=platform.python_version(),
                node=sp.check_output(['node','-v'], text=True).strip(),
                rustc=sp.check_output(['rustc','-V'], text=True).strip(),
                tiktoken=tiktoken.__version__, encoding=ENC.name,
                inputs=inputs, results=records)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as folder:
        print(json.dumps(benchmark(Path(folder)), indent=2))
