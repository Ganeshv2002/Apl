#!/usr/bin/env python3
"""Proof-backed impact analysis for a proposed APL patch.

For every function a patch can affect, the old and new versions are compared
by the compiler's native impact command, including defaults and input domains. The report also
re-proves contracts, maps affected functions to their requirement metadata,
replays example cases and compares effects. Nothing is written to disk.

Usage: python3 tools/impact.py [--compiler PATH] FILE PATCH.json
       python3 tools/impact.py [--compiler PATH] ORIGINAL.apl EDITED.apl
"""
import argparse
import json
import re
import tempfile
import sys
from pathlib import Path

if __package__:
    from . import agent, project
else:
    import agent
    import project

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apl

def functions(compiler, source):
    index = agent.call(compiler, 'context', source)
    found = {}
    for fn in index.get('functions', [index]):
        found[fn['symbol']] = dict(code=fn['code'], context=fn.get('context', {}),
                                   card=agent.call(compiler, 'deps', source, fn['symbol']))
    ir = agent.call(compiler, 'ir', source)
    for fn in ir['functions']:
        if fn['name'] in found:
            found[fn['name']]['params'] = fn['params']
            if fn['name'] == 'main':
                found['main']['inputs'] = [b[0] for group in fn['groups'] for b in group if b[1] is True]
    return found


SAMPLES = 400


def bounds(card, names):
    """Integer ranges from requires clauses like `requires x >= 0` and `requires x <= 9`."""
    lo, hi = {n: -10**6 for n in names}, {n: 10**6 for n in names}
    for clause in card['contracts']:
        m = re.fullmatch(r'requires (\w+) (>=|<=) (\(0 - (\d+)\)|-?\d+)', clause.strip())
        if m and m.group(1) in lo:
            value = -int(m.group(4)) if m.group(4) else int(m.group(3))
            (lo if m.group(2) == '>=' else hi)[m.group(1)] = value
    return lo, hi


def sample(compiler, old, new, target, old_fns, new_fns):
    import random
    names = new_fns[target]['inputs'] if target == 'main' else new_fns[target]['params']
    lo, hi = bounds(new_fns[target]['card'], names)
    olo, ohi = bounds(old_fns[target]['card'], names)
    lo = {n: max(lo[n], olo[n]) for n in names}
    hi = {n: min(hi[n], ohi[n]) for n in names}
    if any(lo[n] > hi[n] for n in names):
        return None
    try:
        old_program = program(compiler, old)
        new_program = program(compiler, new)
    except (apl.Error, ValueError):
        return None
    rng = random.Random(7)
    edges = lambda n: [lo[n], hi[n], (lo[n] + hi[n]) // 2]
    for i in range(SAMPLES):
        values = {n: (rng.choice(edges(n)) if i % 3 == 0 else rng.randint(lo[n], hi[n])) for n in names}
        try:
            a = call_program(old_program, target, values)
            b = call_program(new_program, target, values)
        except (apl.Error, KeyError):
            continue
        if a != b:
            return dict(witness=values, old=a, new=b)
    return None


def program(compiler, source):
    ir = agent.call(compiler, 'ir', source)
    for function in ir['functions']:
        function['ensures'] = []
    return apl.Parser(source.decode()).from_ir(ir)


def call_program(prog, symbol, values):
    if symbol == 'main':
        return apl.run(prog, values=[values[k] for k in prog.inputs])
    target = prog.helpers[symbol]
    return apl.run(target, args=[values[k] for k in target.params], helpers=prog.helpers)


def cases(compiler, entry, new):
    path = project.case_path(entry)
    if not path.exists():
        return []
    failing = []
    parsed = program(compiler, new)
    for number, line in enumerate(path.read_text().splitlines(), 1):
        case = json.loads(line)
        if 'expected' not in case:
            continue
        try:
            value = call_program(parsed, case['symbol'], case['inputs'])
        except (apl.Error, KeyError) as error:
            value = f'error {getattr(error, "info", {}).get("code", "")}'.strip()
        if value != case['expected']:
            failing.append(dict(case=f'{path.name}:{number}', symbol=case['symbol'],
                                inputs=case['inputs'], expected=case['expected'], new=value))
    return failing


def validate(patch):
    kinds = set(agent.KINDS)
    if not isinstance(patch, dict) or not set(patch) <= kinds | {'revision'} or not set(patch) & kinds:
        raise ValueError('Expected any of functions, returns, requires, ensures and an optional revision')
    for kind in kinds & set(patch):
        if not isinstance(patch[kind], dict) or not patch[kind]:
            raise ValueError(f'Expected a nonempty symbol map for {kind}')


def load_source(compiler, path):
    return project.load(compiler, path)[0] if b'import ' in path.read_bytes()[:400] else path.read_bytes()


def impact(compiler, entry, patch=None, edited=None, brief=False):
    """Impact of a patch, or of an edited copy of entry (a working copy against its original)."""
    old = load_source(compiler, entry)
    if edited is not None:
        new = load_source(compiler, edited)
    else:
        validate(patch)
        if 'revision' in patch and patch['revision'] != agent.revision(old):
            raise ValueError('Stale revision')
        new = agent.patched(compiler, old, patch)
    with tempfile.TemporaryDirectory() as directory:
        proposed = Path(directory)/'edited.apl'
        proposed.write_bytes(new)
        report = agent.call(compiler, 'impact', old, proposed, *(['--brief'] if brief else []))
    # Preserve positive sampled evidence for inconclusive calculations.
    # Sampling cannot establish equivalence or discharge a contract.
    unknown = [n for n,row in report['behaviour'].items() if row['status']=='unknown']
    if unknown:
        left, right = functions(compiler, old), functions(compiler, new)
        for name in unknown:
            found = sample(compiler, old, new, name, left, right)
            if found:
                report['behaviour'][name] = dict(status='changed', evidence='sampled', **found)
                if name == 'main':
                    report['summary'] = 'changes program output'
                for req in report['requirements']:
                    if req['symbol']==name and req['status']=='review':
                        req['status']='behaviour-changed'
    report['cases_failing'] = cases(compiler,entry,new)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--compiler', default=str(Path(__file__).resolve().parents[1]/'build'/'aplc'))
    parser.add_argument('--brief', action='store_true', help='Count unaffected symbols and compact JSON')
    parser.add_argument('path', type=Path)
    parser.add_argument('patch', type=Path, help='a PATCH.json, or an edited copy of FILE ending in .apl')
    args = parser.parse_args()
    try:
        if args.patch.suffix == '.apl':
            report = impact(args.compiler, args.path, edited=args.patch, brief=args.brief)
        else:
            report = impact(args.compiler, args.path, json.loads(args.patch.read_text()), brief=args.brief)
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(report, separators=(',', ':')) if args.brief else json.dumps(report, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
