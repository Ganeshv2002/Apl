"""Offline, independent grading of reviewed patches. Never execute arbitrary replies."""
from collections import defaultdict
from itertools import product
import argparse
import hashlib
import json
from pathlib import Path
import subprocess as sp
import tempfile
import time

from sessions import ARMS, FIX, MODEL, ROOT, load, rust_build

LO, HI = -(2**63), 2**63-1
# Small, reviewed source transformations for positive controls. Other valid
# solutions require separate source review before adding their exact hash.
CONTROLS = {
    'P02': [('balance - min(balance, credit)', 'min(limit, balance - min(balance, credit))'),
            ('.unwrap()', '.unwrap().min(limit)')],
    'P03': [('amount / divisor', 'div_or(amount, divisor, 0)'), ('.unwrap()', '.unwrap_or(0)')],
    'P04': [('/ 100', '/ 10000')]*2,
    'P05': [('[c, b, a]', '[a, b, c]')]*2,
    'P06': [('return raw', 'return max(raw, 0)'), ('{ raw }', '{ raw.max(0) }')],
}
# Source digests reviewed against the pinned starters before execution.
# P02 swaps the two arguments of the outer min relative to the control.
REVIEWED = {
    ('P02', 'native', 'df69438adec150b5f2610b6698baaacab95fa68f0772a0c751afca69270be23a'),
    ('P02', 'claude', 'df69438adec150b5f2610b6698baaacab95fa68f0772a0c751afca69270be23a'),
}


def cases(task):
    if task == 'P02':
        for a, b, limit in product([0, 1, 2, 41, 95, HI-1, HI], repeat=3):
            yield (a, b, limit), min(max(a-b, 0), limit)
    elif task == 'P03':
        for a, b in product([LO, LO+1, -17, -3, -1, 0, 1, 2, 7, HI], repeat=2):
            valid = b != 0 and (a, b) != (LO, -1)
            yield (a, b), (abs(a)//abs(b)) * (-1 if (a < 0) != (b < 0) else 1) if valid else 0
    elif task == 'P04':
        for a, b in product([0, 1, 2, 99, 100, 9999, 10000, 12345, 999999, 1000000],
                            [0, 1, 2, 50, 99, 100, 999, 9999, 10000]):
            yield (a, b), 2*((a*b)//10000)
    elif task == 'P05':
        for digits in product(range(10), repeat=3):
            yield digits, int(''.join(map(str, digits)))
    elif task == 'P06':
        for a in [LO, LO+1, -100, -2, -1, 0, 1, 2, 3, 11, 18, HI-1, HI]:
            yield (a,), max(a, 0)//2
    else:
        raise ValueError(task)


def apply(src, answer):
    edits = json.loads(answer)
    if not isinstance(edits, list) or not edits:
        raise ValueError('Missing patch')
    for pair in edits:
        if (not isinstance(pair, list) or len(pair) != 2 or
                not all(isinstance(v, str) for v in pair) or not pair[0] or pair[0] not in src):
            raise ValueError('Invalid replacement')
        src = src.replace(*pair)
    return src


def sources(task, arm):
    rust = arm in ('rust', 'enhanced')
    src = (ROOT/FIX/(task+('.rs' if rust else '.apl'))).read_text()
    return src, src.replace(*CONTROLS[task][rust])


def grade(task, arm, src, claude):
    starter, control = sources(task, arm)
    digest = hashlib.sha256(src.encode()).hexdigest()
    if src not in (starter, control) and (task, arm, digest) not in REVIEWED:
        raise ValueError(f'Unreviewed candidate {task} {arm} {digest}')
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        examples = list(cases(task))
        if arm in ('native', 'claude'):
            path = folder/'case.apl'
            path.write_text(src)
            compiler = (claude if arm == 'claude' else ROOT)/'build/aplc'
            p = sp.run([compiler, 'build', path, '-o', folder/'run'], timeout=30, capture_output=True)
            if p.returncode or json.loads(p.stdout).get('status') != 'proved':
                return False, 0
        else:
            p = rust_build(src, folder, len(examples[0][0]))
            if p.returncode:
                return False, 0
        for index, (args, expected) in enumerate(examples):
            p = sp.run([folder/'run', *map(str, args)], timeout=3, capture_output=True)
            if p.returncode or p.stdout != f'{expected}\n'.encode():
                return False, index
        return True, len(examples)


def controls(claude):
    for arm in ['native', 'claude', 'rust']:
        for task in CONTROLS:
            starter, fixed = sources(task, arm)
            if grade(task, arm, starter, claude)[0]:
                raise ValueError('Starter accepted')
            accepted, count = grade(task, arm, fixed, claude)
            if not accepted:
                raise ValueError((arm, task, count))
            print(arm, task, count, flush=True)


def summarize(rows):
    todo = set(product(CONTROLS, ARMS))
    totals = defaultdict(lambda: dict(accepted=0, tokens=0, ms=0))
    for row in rows:
        key = row['task'], row['arm']
        if key not in todo or row['model'] != MODEL or type(row['accepted']) is not bool:
            raise ValueError('Unmatched trial')
        todo.remove(key)
        group = totals[row['arm']]
        group['accepted'] += row['accepted']
        for field in ('input_tokens', 'output_tokens'):
            count = row['usage'][field]
            if type(count) is not int or count < 0:
                raise ValueError('Missing usage')
            group['tokens'] += count
        group['ms'] += row['setup_ms']+row['agent_ms']+row['grade_ms']
    if todo:
        raise ValueError('Incomplete sessions')
    for group in totals.values():
        for field in ('tokens', 'ms'):
            group[field+'_per_accepted'] = group[field]/group['accepted'] if group['accepted'] else None
    return totals


def evaluate(path, claude):
    rows = []
    for line in path.read_text().splitlines():
        row = json.loads(line)
        start = time.perf_counter_ns()
        starter, _ = sources(row['task'], row['arm'])
        try:
            candidate = apply(starter, row['answer'])
        except ValueError:
            accepted, count = False, 0
        else:
            accepted, count = grade(row['task'], row['arm'], candidate, claude)
        row.update(accepted=accepted, passed_cases=count,
                   grade_ms=(time.perf_counter_ns()-start)/1e6)
        rows.append(row)
    print(json.dumps(dict(summary=summarize(rows), trials=rows), indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('claude', type=Path)
    parser.add_argument('--attempts', type=Path)
    args = parser.parse_args()
    load()
    if args.attempts:
        evaluate(args.attempts, args.claude.resolve())
    else:
        controls(args.claude.resolve())
