"""Project commands. Every language query goes through the Rust compiler."""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def wire(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':'))


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=Path('build/aplc'))
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ['context', 'check', 'find', 'tokens', 'run']:
        cmd = commands.add_parser(action)
        cmd.add_argument('path', type=Path)
        if action == 'run':
            cmd.add_argument('--inputs', type=int, nargs='*', default=[])
            cmd.add_argument('--key')
            cmd.add_argument('--ledger', type=Path, default=Path('build/results.sqlite'))
            mode = cmd.add_mutually_exclusive_group()
            mode.add_argument('--record', type=Path)
            mode.add_argument('--replay', type=Path)
        if action == 'check':
            cmd.add_argument('--capture', action='store_true')
        if action == 'context':
            cmd.add_argument('symbol')
            detail = cmd.add_mutually_exclusive_group()
            detail.add_argument('--level', type=int, choices=range(5), default=2)
            detail.add_argument('--implementation', action='store_true')
            cmd.add_argument('--bytes', type=int, default=2048)
        if action == 'find':
            cmd.add_argument('--requirement', required=True)
    return parser.parse_args()


def native_card(args):
    level = 'impl' if args.implementation else str(args.level)
    try:
        proc = subprocess.run([args.compiler.resolve(), 'card', args.path, args.symbol,
                               level, str(args.bytes)], capture_output=True)
        if not proc.returncode:
            sys.stdout.buffer.write(proc.stdout)
            return 0
        message = proc.stderr.decode().strip()
        try:
            error = json.loads(message)
        except ValueError:
            error = message
    except OSError as exc:
        error = str(exc)
    print(wire(dict(status='failed', error=error)), file=sys.stderr)
    return 1


# Finish native CLI requests before loading the interpreter and execution ledger.
if __name__ == '__main__':
    args = arguments()
    if args.action == 'context':
        sys.exit(native_card(args))


import sqlite3
import tempfile

if __package__:
    from . import project, execution
    from .agent import call, revision
else:
    import project, execution
    from agent import call, revision


def context(compiler, source, symbol, level, budget, location=None):
    info = call(compiler, 'deps', source, symbol)
    card = {'symbol': symbol, 'line': info['line']}
    if location:
        card.update(location)
    fields = [('signature', 'context'), ('contracts', 'effects'),
              ('calls', 'callers', 'dependencies', 'recheck'), ('revision', 'code')]
    info['revision'] = revision(source)
    info['code'] = source[slice(*info['bytes'])].decode()
    for n in range(level, -1, -1):
        result = dict(card, level=n)
        for group in fields[:n]:
            result.update((k, info[k]) for k in group)
        if n < level:
            result['omitted'] = [k for group in fields[n:level] for k in group]
        if len(wire(result).encode()) + 1 <= budget:
            return result
    raise ValueError('Budget cannot fit symbol and omission list')


def find(compiler, path, req):
    files = [path] if path.is_file() else sorted(path.rglob('*.apl'))
    if not files:
        raise ValueError('No APL sources')
    hits = []
    for file in files:
        source, locations = project.load(compiler, file)
        data = call(compiler, 'context', source)
        for fn in data.get('functions', [data]):
            if fn['context'].get('req') == req:
                item = dict(symbol=fn['symbol'], **locations[fn['symbol']])
                if item not in hits:
                    hits.append(item)
    return dict(req=req, matches=hits)


def tokens(path):
    """One externally graded final outcome per trial, including all retries."""
    seen, totals = set(), {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        key = row['arm'], row['trial']
        if key in seen or type(row['accepted']) is not bool or not all(key):
            raise ValueError('Invalid outcome or duplicate trial')
        seen.add(key)
        counts = row['input'], row['output']
        if any(type(n) is not int or n < 0 for n in counts) or not sum(counts):
            raise ValueError('Expected actual session token counts')
        group = totals.setdefault(row['arm'], dict(trials=0, accepted=0, tokens=0))
        group['trials'] += 1
        group['accepted'] += row['accepted']
        group['tokens'] += sum(counts)
    if not seen:
        raise ValueError('Empty study')
    for g in totals.values():
        g['tokens_per_accepted'] = g['tokens'] / g['accepted'] if g['accepted'] else None
    return totals


def build(compiler, source, folder, trace=False):
    path = folder/'source.apl'
    path.write_bytes(source)
    binary = folder/'program'
    proc = subprocess.run([compiler, 'trace-build' if trace else 'build', path, '-o', binary], capture_output=True, text=True)
    if proc.returncode:
        raise ValueError(proc.stderr.strip().splitlines()[-1] if proc.stderr else 'Build failed')
    return binary, json.loads(proc.stdout)


def check(compiler, source, cases=()):
    with tempfile.TemporaryDirectory() as tmp:
        binary, proof = build(compiler, source, Path(tmp))
        return dict(status='passed', proof=proof['status'], native='built',
                    symbolic_inputs=proof['symbolic_inputs'], tests=project.validate(compiler, source, binary, cases))


def main(args=None):
    if args is None:
        args = arguments()
    if args.action == 'context':
        return native_card(args)
    compiler = args.compiler.resolve()
    try:
        if args.action == 'tokens':
            result = tokens(args.path)
        elif args.action == 'find':
            result = find(compiler, args.path, args.requirement)
        elif args.action == 'run':
            source, _ = project.load(compiler, args.path)
            with tempfile.TemporaryDirectory() as tmp:
                result = execution.execute(args.path, source, compiler, build, Path(tmp), args)
        else:
            source, _ = project.load(compiler, args.path)
            execution.policy(args.path)
            path = project.case_path(args.path)
            cases = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
            try:
                result = check(compiler, source, cases)
            except ValueError as failure:
                if args.capture and str(failure).startswith('{'):
                    project.capture(args.path, json.loads(str(failure)))
                raise
        print(wire(result))
        return 0
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        try:
            error = json.loads(str(exc))
            if isinstance(error, dict) and 'counterexample' in error:
                error.pop('hint', None)
        except ValueError:
            error = str(exc)
        print(wire(dict(status='failed', error=error)), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(args))
