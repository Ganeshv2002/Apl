"""Frozen pre-migration oracle. Do not extend with production syntax."""
import re
from apl import Token, Program, Call, Error, MAX, COMPARE
TOKEN = re.compile(r'"[^"\n]*"|//[^\n]*|\s+|->|<=|>=|==|!=|[a-zA-Z_][a-zA-Z_0-9]*|[0-9]+|.')
NAME = re.compile(r'[a-zA-Z_][a-zA-Z_0-9]*')
RESERVED = {'len', 'fold', 'if', 'else', 'record', 'fn', 'main', 'Int', 'let', 'return', 'min', 'requires', 'ensures', 'result', 'concurrent', 'input'}

PRECEDENCE = {'+': 1, '-': 1, '*': 2, '/': 2}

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
