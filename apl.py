"""APL 0.6 — expression compiler and reference interpreter."""
import argparse
import hashlib
import operator
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple

MAX = 2**63 - 1
TOKEN = re.compile(r'"[^"\n]*"|//[^\n]*|\s+|->|<=|>=|==|!=|[a-zA-Z_][a-zA-Z_0-9]*|[0-9]+|.')
NAME = re.compile(r'[a-zA-Z_][a-zA-Z_0-9]*')
PRECEDENCE = {'+': 1, '-': 1, '*': 2, '/': 2}


class Token(NamedTuple):
    text: str
    line: int
    column: int


RESERVED = {'len', 'fold', 'if', 'else', 'record', 'fn', 'main', 'Int', 'let', 'return', 'min', 'requires', 'ensures', 'result', 'concurrent', 'input'}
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


class Call(NamedTuple):
    token: Token
    args: tuple


class Error(Exception):
    def __init__(self, token, code, message):
        self.info = dict(code=code, line=token.line, column=token.column, message=message)
        super().__init__(message)


def lex(source):
    line = column = 1
    for match in TOKEN.finditer(source):
        word = match.group()
        if not word.isspace() and not word.startswith('//'):
            yield Token(word, line, column)
        if '\n' in word:
            line += word.count('\n')
            column = 1 + len(word.rsplit('\n', 1)[1])
        else:
            column += len(word)
    yield Token('', line, column)


class Parser:
    def __init__(self, source):
        self.tokens = lex(source)
        self.current = next(self.tokens)
        self.names = set()

    def take(self, expected=None):
        tok = self.current
        if expected is not None and tok.text != expected:
            raise Error(tok, 'E001', f"Expected {expected!r}, found {tok.text!r}")
        if tok.text:
            self.current = next(self.tokens)
        return tok

    def program(self):
        self.helpers = {}
        self.records = {}
        while self.current.text == 'record':
            self.take()
            name = self.take()
            if not NAME.fullmatch(name.text) or name.text in RESERVED or name.text in self.records:
                raise Error(name,'E027','Invalid or duplicate record')
            self.take('{')
            fields = []
            while True:
                field = self.take()
                if not NAME.fullmatch(field.text) or field.text in RESERVED or field.text in fields:
                    raise Error(field,'E027','Invalid or duplicate field')
                fields.append(field.text)
                self.take(':')
                self.take('Int')
                if self.current.text != ',':
                    break
                self.take(',')
            self.take('}')
            self.records[name.text] = fields
        while True:
            fn = self.function()
            if fn.name == 'main':
                self.take('')
                return fn
            self.helpers[fn.name] = fn

    def function(self):
        self.names = set()
        self.objects = {}
        self.lists = {}
        metadata = {}
        if self.current.text == 'context':
            self.take()
            self.take('{')
            while self.current.text != '}':
                key = self.take()
                if key.text not in ('functionality','architecture','intent','business') or key.text in metadata:
                    raise Error(key,'E015','Unknown or duplicate context field')
                value = self.take()
                if not value.text.startswith('"') or len(value.text)<2 or not value.text[1:-1].strip():
                    raise Error(value,'E015','Expected nonempty quoted context')
                metadata[key.text] = value.text[1:-1]
            if len(metadata)!=4:
                raise Error(self.current,'E015','Context needs all four fields')
            self.take('}')
        self.take('fn')
        symbol = self.take()
        if (not NAME.fullmatch(symbol.text) or symbol.text in self.helpers or symbol.text in self.records
                or symbol.text in RESERVED - {'main'}):
            raise Error(symbol,'E023','Invalid or duplicate function')
        self.take('(')
        params = []
        types = []
        if symbol.text != 'main' and self.current.text != ')':
            while True:
                param = self.take()
                if not NAME.fullmatch(param.text) or param.text in RESERVED or param.text in self.names:
                    raise Error(param,'E002','Invalid or duplicate parameter')
                self.names.add(param.text)
                self.take(':')
                kind = self.take()
                types.append(kind.text)
                if kind.text == 'Int':
                    params.append(param.text)
                elif kind.text in self.records:
                    self.objects[param.text] = kind.text
                    params.extend(param.text+'.'+f for f in self.records[kind.text])
                else:
                    raise Error(kind,'E027','Unknown parameter type')
                if self.current.text != ',':
                    break
                self.take(',')
        for word in (')', '->', 'Int', '{'):
            self.take(word)
        statements = []
        groups = {}
        inputs = []
        while self.current.text in ('let','concurrent','input'):
            concurrent = self.current.text == 'concurrent'
            if concurrent:
                self.take()
                self.take('{')
            pending = {}
            while self.current.text == 'let' or (not concurrent and self.current.text == 'input'):
                if self.current.text == 'input' and symbol.text != 'main':
                    raise Error(self.current,'E019','Use typed parameters in helpers')
                symbolic = self.take().text == 'input'
                name = self.take()
                if not NAME.fullmatch(name.text) or name.text in RESERVED:
                    raise Error(name, 'E002', 'Expected a non-reserved identifier')
                if name.text in self.names or name.text in pending:
                    raise Error(name, 'E003', f'Duplicate binding {name.text}')
                self.take('=')
                pos = self.current
                if not symbolic and not concurrent and pos.text == '[':
                    self.take('[')
                    while True:
                        if len(pending) == 64 or self.current.text == ']':
                            raise Error(self.current,'E030','Expected 1 to 64 elements')
                        pending[f'{name.text}.{len(pending)}'] = self.expr()
                        if self.current.text != ',':
                            break
                        self.take(',')
                    self.take(']')
                    self.names.add(name.text)
                    self.lists[name.text] = len(pending)
                    break
                if not symbolic and not concurrent and pos.text in self.records:
                    from itertools import chain
                    following = next(self.tokens)
                    self.tokens = chain([following], self.tokens)
                    if following.text == '{':
                        self.take()
                        self.take('{')
                        for i, field in enumerate(self.records[pos.text]):
                            if i:
                                self.take(',')
                            if self.current.text != field:
                                raise Error(self.current,'E028','Expected named fields in declaration order')
                            self.take()
                            self.take(':')
                            pending[name.text+'.'+field] = self.expr()
                        self.take('}')
                        self.names.add(name.text)
                        self.objects[name.text] = pos.text
                        break
                expr = self.expr()
                if symbolic:
                    if not pos.text.isdigit() or len(expr)!=1 or not expr[0].text.isdigit():
                        raise Error(pos,'E019','Input requires a literal default')
                    inputs.append(name.text)
                pending[name.text] = expr
                if not concurrent:
                    break
            if concurrent:
                if not 2 <= len(pending) <= 8:
                    raise Error(self.current,'E016','Expected 2 to 8 independent bindings')
                self.take('}')
                groups[len(statements)] = len(pending)
            self.names.update(pending)
            statements.extend(pending.items())
        pre = self.contracts('requires')
        self.names.add('result')
        post = self.contracts('ensures')
        self.names.remove('result')
        self.take('return')
        value = self.expr()
        self.take('}')
        return Program(statements, pre, post, value, metadata, groups, inputs, symbol.text, params, self.helpers if symbol.text=='main' else {}, types, self.records)

    def contracts(self, keyword):
        clauses = []
        while self.current.text == keyword:
            self.take()
            left = self.expr()
            op = self.take()
            if op.text not in COMPARE:
                raise Error(op, 'E010', 'Expected a comparison')
            clauses.append((op, left, self.expr()))
        return clauses

    def expr(self, minimum=1):
        tok = self.take()
        word = tok.text
        if word == '(':
            left = self.expr()
            self.take(')')
        elif word in ('fold','len'):
            self.take('(')
            name = self.take()
            if name.text not in self.lists:
                raise Error(name,'E030','Expected list')
            count = self.lists[name.text]
            if word == 'len':
                left = (tok._replace(text=str(count)),)
            else:
                self.take(',')
                left = self.expr()
                self.take(',')
                reducer = self.take()
                if reducer.text not in self.helpers:
                    raise Error(reducer,'E021','Unknown reducer')
                if self.helpers[reducer.text].types != ['Int','Int']:
                    raise Error(reducer,'E022','Reducer needs two Int parameters')
                for i in range(count):
                    item = (name._replace(text=f'{name.text}.{i}'),)
                    left = Call(reducer,(left,item))
            self.take(')')
        elif word in self.lists:
            self.take('[')
            index = self.take()
            if not re.fullmatch('[0-9]+',index.text) or len(index.text.lstrip('0')) > 2 or int(index.text.lstrip('0') or '0') >= self.lists[word]:
                raise Error(index,'E030','Expected in-range literal index')
            self.take(']')
            left = (tok._replace(text=word+'.'+(index.text.lstrip('0') or '0')),)
        elif word == 'if':
            a = self.expr()
            op = self.take()
            if op.text not in COMPARE:
                raise Error(op,'E010','Expected a comparison')
            b = self.expr()
            self.take('{')
            yes = self.expr()
            self.take('}')
            self.take('else')
            self.take('{')
            left = (tok, (op, a, b), yes, self.expr())
            self.take('}')
        elif word == 'min':
            self.take('(')
            a = self.expr()
            self.take(',')
            left = (tok, a, self.expr())
            self.take(')')
        elif re.fullmatch('[0-9]+', word):
            if len(word) > 19 or int(word) > MAX:
                raise Error(tok, 'E004', 'Literal exceeds 19 digits or signed 64-bit range')
            left = (tok,)
        elif NAME.fullmatch(word) and self.current.text == '(':
            if word not in self.helpers:
                raise Error(tok,'E021','Unknown or recursive helper')
            self.take('(')
            args = []
            types = self.helpers[word].types
            index = 0
            if self.current.text != ')':
                while True:
                    if index >= len(types):
                        raise Error(tok,'E022','Wrong argument count')
                    kind = types[index]
                    if kind == 'Int':
                        args.append(self.expr())
                    else:
                        obj = self.current
                        if self.objects.get(obj.text) != kind:
                            raise Error(obj,'E028','Expected matching record argument')
                        self.take()
                        args.extend((obj._replace(text=obj.text+'.'+f),) for f in self.records[kind])
                    index += 1
                    if self.current.text != ',':
                        break
                    self.take(',')
            self.take(')')
            if index != len(types):
                raise Error(tok,'E022','Wrong argument count')
            left = Call(tok,tuple(args))
        elif word in self.objects:
            if self.current.text != '.':
                raise Error(tok,'E028','Expected field selection')
            self.take('.')
            field = self.take()
            if field.text not in self.records[self.objects[word]]:
                raise Error(field,'E028','Unknown field')
            left = (tok._replace(text=word+'.'+field.text),)
        elif word in self.names:
            left = (tok,)
        elif NAME.fullmatch(word):
            raise Error(tok, 'E005', f'Unknown binding {word}')
        else:
            raise Error(tok, 'E006', 'Expected integer expression')
        while PRECEDENCE.get(self.current.text, 0) >= minimum:
            op = self.take()
            left = (op, left, self.expr(PRECEDENCE[op.text] + 1))
        return left


def evaluate(node, env):
    if isinstance(node,Call):
        helpers = env[None]
        args = [evaluate(arg,env) for arg in node.args]
        return run(helpers[node.token.text],args,helpers)
    tok = node[0]
    op = tok.text
    if len(node) == 1:
        return int(op) if op.isdigit() else env[op]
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
        result = {'+': int.__add__, '-': int.__sub__, '*': int.__mul__, 'min': min}[op](a,b)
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


def variable(key):
    if '.' in key:
        name, field = key.split('.')
        return f'f{len(name)}_{name}_{field}'
    return 'v_' + key


def rust_expr(node):
    if isinstance(node,Call):
        return 'apl_'+node.token.text+'('+', '.join(map(rust_expr,node.args))+')'
    word = node[0].text
    if len(node) == 1:
        return f'{int(word)}i64' if word.isdigit() else variable(word)
    if word == 'if':
        cmp, left, right = node[1]
        return (f'if {rust_expr(left)} {cmp.text} {rust_expr(right)} '
                f'{{ {rust_expr(node[2])} }} else {{ {rust_expr(node[3])} }}')
    a, b = map(rust_expr, node[1:])
    if word == 'min':
        return f'std::cmp::min({a}, {b})'
    method = {'+':'add', '-':'sub', '*':'mul', '/':'div'}[word]
    return f'({a}).checked_{method}({b}).expect("arithmetic error")'


def emit_rust(program):
    lines = [emit_rust(helper).rstrip() for helper in program.helpers.values()]
    params = ', '.join(variable(name)+': i64' for name in program.params)
    lines.append('fn main() {' if program.name=='main' else f'fn apl_{program.name}({params}) -> i64 {{')

    if program.inputs:
        runtime = Path(__file__).with_name('compiler').joinpath('inputs.rs.txt').read_text()
        lines.append(runtime.replace('COUNT',str(len(program.inputs))).rstrip())

    def checks(clauses, code):
        failures = []
        i = 0
        while i < len(clauses):
            op, left, right = clauses[i]
            i += 1
            # Never evaluate a potentially trapping upper bound eagerly.
            if i < len(clauses) and op.text == '>=' and len(left) == len(right) == 1:
                upper, subject, limit = clauses[i]
                if (upper.text == '<=' and len(subject) == len(limit) == 1
                        and left[0].text == subject[0].text and NAME.fullmatch(left[0].text)
                        and right[0].text.isdigit() and limit[0].text.isdigit()):
                    failures.append(f'!({rust_expr(right)}..={rust_expr(limit)}).contains(&{rust_expr(left)})')
                    i += 1
                    continue
            failures.append(f'!({rust_expr(left)} {op.text} {rust_expr(right)})')
        if failures:
            cond = ' || '.join(failures)
            lines.append(f'    if {cond} {{ eprintln!("{code}"); std::process::exit(1); }}')

    i = 0
    while i < len(program.bindings):
        count = program.groups.get(i,1)
        group = program.bindings[i:i+count]
        i += count
        if count == 1:
            name,node = group[0]
            value = rust_expr(node)
            if name in program.inputs:
                value = f'apl_args.get({program.inputs.index(name)}).copied().unwrap_or({value})'
            lines.append(f'    let {variable(name)} = {value};')
            continue
        names = ', '.join('v_'+name for name,_ in group)
        lines.append(f'    let ({names}) = std::thread::scope(|scope| {{')
        for name,node in group:
            lines.append(f'        let h_{name} = scope.spawn(move || {rust_expr(node)});')
        for name,_ in group:
            lines.append(f'        let r_{name} = h_{name}.join();')
        values = ', '.join(f'r_{name}.expect("concurrent task failed")' for name,_ in group)
        lines.extend(['        ('+values+')','    });'])
    checks(program.requires, 'E011')
    lines.append(f'    let v_result = {rust_expr(program.value)};')
    checks(program.ensures, 'E012')
    lines.append('    println!("{}", v_result);' if program.name=='main' else '    v_result')
    return '\n'.join(lines + ['}'])


def inspect_program(program, source):
    def tree(node):
        if isinstance(node,Call):
            return ['call',node.token.text,*map(tree,node.args)]
        word = node[0].text
        if len(node) == 1:
            return int(word) if word.isdigit() else word
        return [word, *map(tree,node[1:])]
    return dict(schema=1, name=program.name,params=program.params,types=program.types,records=program.records,
                helpers=[inspect_program(fn,source) for fn in program.helpers.values()],context=program.context, groups=program.groups, inputs=program.inputs, revision=hashlib.sha256(source.encode()).hexdigest(),
                intent=[line.strip()[len('// intent '):].strip() for line in source.split('\n')
                        if line.strip().startswith('// intent ')],
                bindings=[[name, tree(node)] for name, node in program.bindings],
                requires=list(map(tree, program.requires)), ensures=list(map(tree, program.ensures)),
                returns='Int', value=tree(program.value))


def rename(source, program, old, new):
    if program.helpers or program.records or any('.' in n for n,_ in program.bindings):
        raise Error(Token(old,1,1),'E013','Rename currently supports single-function files with scalar bindings')
    # With a single flat scope, every token matching a declared name resolves to it.
    names = dict(program.bindings)
    if old not in names or not NAME.fullmatch(new) or new in RESERVED or new in names:
        raise Error(Token(old, 1, 1), 'E013', 'Invalid rename or name collision')
    updated = TOKEN.sub(lambda m: new if m.group() == old else m.group(), source)
    Parser(updated).program()
    return updated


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
                import subprocess
                if args.output.resolve()==args.file.resolve() or (args.output.exists() and args.output.samefile(args.file)):
                    raise Error(Token('',1,1),'E009','Output would overwrite source')
                return subprocess.run(['rustc','--edition=2021','-O','-','-o',args.output],
                                      input=emit_rust(program),text=True).returncode
        elif args.action == 'run':
            try:
                if any(not re.fullmatch(r'[+-]?[0-9]+',s) for s in args.args or []):
                    raise ValueError
                values = [int(s) for s in args.args or []]
            except ValueError:
                raise Error(Token('',1,1),'E029','Invalid integer input')
            print(run(program,values=values))
        elif args.action == 'emit-rust':
            print(emit_rust(program))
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
