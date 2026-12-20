"""APL 0.6 — expression compiler and reference interpreter."""
import argparse
import atexit
import bisect
import functools
import subprocess
import tempfile
import hashlib
import operator
import os
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple

MAX = 2**63 - 1


class Token(NamedTuple):
    text: str
    line: int
    column: int


COMPARE = {'<': operator.lt, '<=': operator.le, '>': operator.gt,
           '>=': operator.ge, '==': operator.eq, '!=': operator.ne}


class Program(NamedTuple):
    bindings: list
    requires: list
    ensures: list
    value: tuple
    context: dict
    groups: dict
    inputs: list
    name: str
    params: list
    helpers: dict
    types: list
    records: dict
    returns: str = "Int"


class Call(NamedTuple):
    token: Token
    args: tuple


class Error(Exception):
    def __init__(self, token, code, message):
        self.info = dict(code=code, line=token.line, column=token.column, message=message)
        super().__init__(message)


@functools.lru_cache(maxsize=1)
def native_driver():
    """Build once per Python process. Use a private directory for executables."""
    if os.environ.get('APL_COMPILER'):
        return Path(os.environ['APL_COMPILER']).resolve(strict=True)
    folder = tempfile.TemporaryDirectory()
    compiler = Path(folder.name)/'aplc'
    entry = Path(__file__).resolve().parent/'compiler'/'aplc.rs'
    try:
        result = subprocess.run(['rustc','--edition=2021',entry,'-o',compiler])
        if result.returncode:
            raise OSError('Native compiler build failed')
    except Exception:
        folder.cleanup()
        raise
    atexit.register(folder.cleanup)
    return compiler


class Parser:
    """Compatibility view over the native, typed IR. No Python grammar."""
    def __init__(self, source):
        self.source = source.encode('utf-8')

    def request(self, action, *args):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'input.apl'
            path.write_bytes(self.source)
            result = subprocess.run([native_driver(),action,path,*args],capture_output=True)
        if result.returncode:
            if result.returncode != 1:
                raise OSError('Native IR request failed')
            detail = json.loads(result.stderr)
            raise Error(Token('',detail['line'],detail['column']),detail['code'],detail['message'])
        return result.stdout

    def program(self):
        return self.from_ir(json.loads(self.request('ir')))

    def from_ir(self, ir):
        if ir['schema'] != 1:
            raise ValueError('Unsupported APL IR version')
        starts = [0]+[i+1 for i,c in enumerate(self.source) if c==10]

        def node(data):
            typ, pos, tag, *fields = data
            line = bisect.bisect_right(starts,pos)
            column = len(self.source[starts[line-1]:pos].decode('utf-8'))+1
            def token(text):
                return Token(str(text),line,column)
            if typ == 'Bool':
                return (token(tag),node(fields[0]),node(fields[1]))
            if tag in ('literal','read'):
                return (token(fields[0]),)
            if tag == 'convert':
                return node(fields[1])
            if tag == 'call':
                return Call(token(fields[0]),tuple(map(node,fields[1])))
            if tag == 'fold':
                name,count,initial,reducer = fields
                value = node(initial)
                for index in range(count):
                    value = Call(token(reducer),(value,(token(f'{name}.{index}'),)))
                return value
            if tag == 'binary':
                return (token(fields[0]),node(fields[1]),node(fields[2]))
            if tag == 'if':
                return (token(tag),*map(node,fields))
            raise ValueError('Unsupported IR expression')

        helpers = {}
        for fn in ir['functions']:
            bindings, groups, inputs = [], {}, []
            for group in fn['groups']:
                if len(group)>1:
                    groups[len(bindings)] = len(group)
                for name, symbolic, value in group:
                    bindings.append((name,node(value)))
                    if symbolic:
                        inputs.append(name)
            name = fn['name']
            program = Program(bindings,list(map(node,fn['requires'])),list(map(node,fn['ensures'])),
                              node(fn['value']),fn['context'],groups,inputs,name,fn['params'],
                              helpers if name=='main' else {},fn['types'],ir['records'],fn['returns'])
            if name=='main':
                return program
            helpers[name] = program
        raise ValueError('Missing entry point in compiler response')


def evaluate(node, env):
    if isinstance(node,Call):
        helpers = env[None]
        args = [evaluate(arg,env) for arg in node.args]
        return run(helpers[node.token.text],args,helpers)
    tok = node[0]
    op = tok.text
    if len(node) == 1:
        return int(op) if op.lstrip('-').isdigit() else env[op]
    if op == 'if':
        cmp, left, right = node[1]
        test = COMPARE[cmp.text](evaluate(left, env), evaluate(right, env))
        return evaluate(node[2] if test else node[3], env)
    a = evaluate(node[1], env)
    b = evaluate(node[2], env)
    if op == '/':
        if b == 0:
            raise Error(tok, 'E007', 'Division by zero')
        result = (abs(a) // abs(b)) * (-1 if (a < 0) != (b < 0) else 1)
    else:
        result = {'+': int.__add__, '-': int.__sub__, '*': int.__mul__, 'min': min, 'max': max}[op](a,b)
    if not -MAX-1 <= result <= MAX:
        raise Error(tok, 'E008', 'Signed 64-bit overflow')
    return result


def validate(clauses, env, code):
    for op, left, right in clauses:
        if not COMPARE[op.text](evaluate(left, env), evaluate(right, env)):
            raise Error(op, code, 'Contract failed')


def run(program, args=(), helpers=None, values=()):
    if values and (len(values) != len(program.inputs) or any(not -MAX-1 <= v <= MAX for v in values)):
        raise Error(Token('',1,1),'E029','Expected one signed integer per input')
    overrides = dict(zip(program.inputs, values))
    env = dict(zip(program.params,args))
    env[None] = program.helpers if helpers is None else helpers
    for name, node in program.bindings:
        env[name] = overrides[name] if name in overrides else evaluate(node, env)
    validate(program.requires, env, 'E011')
    env['result'] = evaluate(program.value, env)
    validate(program.ensures, env, 'E012')
    return env['result']


def native_codegen(source, output=None):
    """Build from the same immutable snapshot that Python verified."""
    with tempfile.TemporaryDirectory() as directory:
        compiler = native_driver()
        snapshot = Path(directory)/'source.apl'
        snapshot.write_bytes(source.encode('utf-8'))
        args = ['emit-rust',snapshot] if output is None else ['build',snapshot,'-o',output]
        return subprocess.run([compiler,*args]).returncode


def inspect_program(program, source):
    def tree(node):
        if isinstance(node,Call):
            return ['call',node.token.text,*map(tree,node.args)]
        word = node[0].text
        if len(node) == 1:
            return int(word) if word.lstrip('-').isdigit() else word
        return [word, *map(tree,node[1:])]
    return dict(schema=1, name=program.name,params=program.params,types=program.types,records=program.records,
                helpers=[inspect_program(fn,source) for fn in program.helpers.values()],context=program.context, groups=program.groups, inputs=program.inputs, revision=hashlib.sha256(source.encode()).hexdigest(),
                intent=[line.strip()[len('// intent '):].strip() for line in source.split('\n')
                        if line.strip().startswith('// intent ')],
                bindings=[[name, tree(node)] for name, node in program.bindings],
                requires=list(map(tree, program.requires)), ensures=list(map(tree, program.ensures)),
                returns=program.returns, value=tree(program.value))


def rename(source, program, old, new):
    return Parser(source).request('rename',old,new).decode('utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['run', 'check', 'emit-rust', 'inspect', 'rename', 'context', 'verify'])
    parser.add_argument('target')
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--limit', type=int, default=1)
    parser.add_argument('--offset', type=int, default=0)
    parser.add_argument('--bytes', type=int, default=4096)
    parser.add_argument('--from', dest='old')
    parser.add_argument('--to', dest='new')
    parser.add_argument('--inputs', nargs='*', default=[])
    parser.add_argument('--output', type=Path)
    parser.add_argument('--args', nargs='+')
    args = parser.parse_args()
    if args.args and args.action != 'run':
        parser.error('--args requires run')
    if args.action != 'verify' and (args.inputs or args.output):
        parser.error('--inputs and --output require verify')
    if args.action == 'context':
        from apl_context import locate
        try:
            data = locate(args.root,args.target,args.limit,args.offset,args.bytes)
            print(json.dumps(data,sort_keys=True,separators=(',',':')))
            return 0
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            print(json.dumps(dict(code='E014', message=str(exc))), file=sys.stderr)
            return 1
    args.file = Path(args.target)
    if args.action == 'rename' and not (args.old and args.new):
        parser.error('rename needs --from and --to')
    try:
        source = args.file.read_bytes().decode('utf-8')
        if args.action == 'emit-rust':
            return native_codegen(source)
        program = Parser(source).program()
        if args.action in ('verify','check'):
            from apl_verify import verify
            try:
                inputs = program.inputs + [x for x in args.inputs if x not in program.inputs]
                report = verify(program,inputs)
                if report['status']=='proved':
                    run(program)  # The concrete build must also satisfy its assumptions.
            except (ValueError, OSError, AttributeError) as exc:
                report = dict(status='unknown',reason=str(exc))
            print(json.dumps(report,sort_keys=True),flush=True)
            if report['status']!='proved':
                return 1
            if args.output:
                if args.output.resolve()==args.file.resolve() or (args.output.exists() and args.output.samefile(args.file)):
                    raise Error(Token('',1,1),'E009','Output would overwrite source')
                return native_codegen(source,args.output)
        elif args.action == 'run':
            try:
                if any(not re.fullmatch(r'[+-]?[0-9]+',s) for s in args.args or []):
                    raise ValueError
                values = [int(s) for s in args.args or []]
            except ValueError:
                raise Error(Token('',1,1),'E029','Invalid integer input')
            print(run(program,values=values))
        elif args.action == 'inspect':
            print(json.dumps(inspect_program(program, source), sort_keys=True, separators=(',', ':')))
        elif args.action == 'rename':
            sys.stdout.write(rename(source, program, args.old, args.new))
    except (Error, OSError, UnicodeError, RecursionError) as exc:
        info = exc.info if isinstance(exc, Error) else dict(code='E009', message=str(exc))
        print(json.dumps(dict(file=str(args.file), **info)), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
