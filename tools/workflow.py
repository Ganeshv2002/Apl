"""Project commands. Every language query goes through the Rust compiler."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

if __package__:
    from .agent import call, revision
else:
    from agent import call, revision


def wire(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':'))


def context(compiler, source, symbol, level, budget):
    info = call(compiler, 'deps', source, symbol)
    card = {'symbol': symbol, 'line': info['line']}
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
        data = call(compiler, 'context', file.read_bytes())
        for fn in data.get('functions', [data]):
            if fn['context'].get('req') == req:
                hits.append(dict(file=str(file), symbol=fn['symbol'], line=fn['line']))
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


def build(compiler, source, folder):
    path = folder/'source.apl'
    path.write_bytes(source)
    binary = folder/'program'
    proc = subprocess.run([compiler, 'build', path, '-o', binary], capture_output=True, text=True)
    if proc.returncode:
        raise ValueError(proc.stderr.strip().splitlines()[-1] if proc.stderr else 'Build failed')
    return binary, json.loads(proc.stdout)


def check(compiler, source):
    with tempfile.TemporaryDirectory() as tmp:
        binary, proof = build(compiler, source, Path(tmp))
        return dict(status='passed', proof=proof['status'], native='built',
                    symbolic_inputs=proof['symbolic_inputs'], tests=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=Path('build/aplc'))
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ['context', 'check', 'find', 'tokens']:
        cmd = commands.add_parser(action)
        cmd.add_argument('path', type=Path)
        if action == 'context':
            cmd.add_argument('symbol')
            cmd.add_argument('--level', type=int, choices=range(5), default=2)
            cmd.add_argument('--bytes', type=int, default=2048)
        if action == 'find':
            cmd.add_argument('--requirement', required=True)
    args = parser.parse_args()
    compiler = args.compiler.resolve()
    try:
        if args.action == 'tokens':
            result = tokens(args.path)
        elif args.action == 'find':
            result = find(compiler, args.path, args.requirement)
        elif args.action == 'context':
            result = context(compiler, args.path.read_bytes(), args.symbol, args.level, args.bytes)
        else:
            result = check(compiler, args.path.read_bytes())
        print(wire(result))
        return 0
    except (ValueError, TypeError, KeyError, OSError) as exc:
        try:
            error = json.loads(str(exc))
            if isinstance(error, dict) and 'counterexample' in error:
                error.pop('hint', None)
        except ValueError:
            error = str(exc)
        print(wire(dict(status='failed', error=error)), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
