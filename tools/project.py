"""Resolve explicit local imports and replay examples against the compiler IR."""
import json
import re
import subprocess
import sys
from pathlib import Path

if __package__:
    from .agent import call
else:
    from agent import call

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apl


def load(compiler, entry):
    """Only the import header lives outside the compiler grammar."""
    seen, active, chunks, locations = {}, set(), [], {}
    offset = 0

    def visit(file, module):
        nonlocal offset
        if file in active:
            raise ValueError(f'Import cycle at {file}')
        if file in seen:
            return seen[file]
        if file.is_symlink():
            raise ValueError('Expected local module files')
        active.add(file)
        lines = file.read_bytes().splitlines(keepends=True)
        direct = set()
        for i, line in enumerate(lines):
            code = line.split(b'//')[0].strip()
            if not code:
                continue
            match = re.fullmatch(rb'import\s+([A-Za-z][A-Za-z0-9]*)', code)
            if not match:
                break
            name = match[1].decode()
            if name in direct:
                raise ValueError('Duplicate import')
            direct.add(name)
            visit(file.with_name(name+'.aplm'), name)
            lines[i] = b'\n'
        chunk = b''.join(lines)+b'\n'
        chunks.append(chunk)
        source = b''.join(chunks)
        probe = source + (b'fn main() -> Int { return 0 }' if module else b'')
        index = call(compiler, 'context', probe)
        for fn in index.get('functions', [index]):
            symbol = fn['symbol']
            if fn['line'] <= offset or module and symbol == 'main':
                continue
            if module and not symbol.startswith(module+'_'):
                raise ValueError(f'Expected {module}_ prefix on {symbol}')
            for callee in fn.get('calls', []):
                owner = locations[callee]['module']
                if owner != module and owner not in direct:
                    raise ValueError(f'Missing direct import of {owner}')
            locations[symbol] = dict(file=str(file), line=fn['line']-offset, module=module)
        offset += chunk.count(b'\n')
        active.remove(file)
        seen[file] = module
    visit(entry, None)
    return b''.join(chunks), locations


def case_path(entry):
    return entry.with_suffix('.cases.jsonl')


def capture(entry, detail):
    # A solver witness supplies inputs, never an independent expected value.
    if 'counterexample' not in detail or 'symbol' not in detail:
        return
    case = dict(symbol=detail['symbol'], inputs=detail['counterexample'], contracts=True)
    path = case_path(entry)
    if path.is_symlink():
        raise ValueError('Expected regular cases file')
    with path.open('a+') as handle:
        import fcntl
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.seek(0)
        text = handle.read()
        if case not in [json.loads(line) for line in text.splitlines()]:
            if text and not text.endswith('\n'):
                handle.write('\n')
            handle.write(json.dumps(case, sort_keys=True)+'\n')


def validate(compiler, source, binary, cases):
    if not cases:
        return 0
    program = apl.Parser(source.decode()).from_ir(call(compiler, 'ir', source))
    for index, case in enumerate(cases, 1):
        name, values = case['symbol'], case['inputs']
        target = program if name == 'main' else program.helpers[name]
        keys = target.inputs if name == 'main' else target.params
        if not isinstance(values, dict) or set(values) != set(keys):
            raise ValueError(f'Case {index} needs inputs {keys}')
        args = [values[k] for k in keys]
        if any(type(v) is not int or not -2**63 <= v < 2**63 for v in args):
            raise ValueError('Expected signed integer inputs')
        try:
            if name == 'main':
                result = apl.run(program, values=args)
                native = subprocess.run([binary, *map(str, args)], capture_output=True)
                if native.returncode or native.stdout != f'{result}\n'.encode():
                    raise ValueError(f'Native disagreement in case {index}')
            else:
                result = apl.run(target, args=args, helpers=program.helpers)
        except apl.Error as err:
            raise ValueError(f'Case {index} {name} failed {err.info["code"]}') from err
        if set(case) == {'symbol','inputs','contracts'} and case['contracts'] is True:
            continue
        if set(case) != {'symbol','inputs','expected'} or type(case['expected']) is not int or case['expected'] != result:
            raise ValueError(f'Case {index} {name} produced {result}, expected {case.get("expected")}')
    return len(cases)
