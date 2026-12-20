"""SMT proof obligations over checked signed 64-bit integer expressions."""
import ctypes as c
import ctypes.util
import re

MAX = 2**63-1
MIN = -2**63


def solve(script, variables):
    path = c.util.find_library('z3')
    if not path:
        raise ValueError('Z3 shared library required')
    lib = c.CDLL(path)
    def api(name, args, result=None):
        f = getattr(lib,'Z3_'+name)
        f.argtypes = args
        f.restype = result
        return f
    ptr, string = c.c_void_p, c.c_char_p
    cfg = api('mk_config', [], ptr)()
    ctx = api('mk_context', [ptr], ptr)(cfg)
    api('del_config',[ptr])(cfg)
    try:
        query = api('eval_smtlib2_string',[ptr,string],string)
        answer = query(ctx,(script+'\n(check-sat)').encode()).decode().strip()
        if answer not in ('sat','unsat','unknown'):
            raise ValueError('Solver did not return a result')
        values = {}
        if answer=='sat' and variables:
            cmd = '(get-value ('+' '.join(variables)+'))'
            raw = query(ctx,cmd.encode()).decode()
            for symbol,negative,number in re.findall(r'\((x\d+)\s+(\(-\s+)?(\d+)',raw):
                values[variables[symbol]] = int(number)*(-1 if negative else 1)
            if len(values)!=len(variables):
                raise ValueError('Incomplete solver model')
        return answer,values
    finally:
        api('del_context',[ptr])(ctx)


def verify(program, inputs, helpers=None):
    # Reference implementation always verifies the complete file.
    if helpers is None:
        helpers=program.helpers
        for helper in helpers.values():
            report=verify(helper,helper.params,helpers)
            if report['status']!='proved':
                return dict(report,function=helper.name)
    variables = {f'x{i}':name for i,name in enumerate(inputs)}
    ids = {v:k for k,v in variables.items()}
    literals = {name for name,node in program.bindings if len(node)==1 and node[0].text.isdigit()}
    if len(ids)!=len(inputs) or not set(inputs)<=literals.union(program.params):
        raise ValueError('Inputs must be distinct literal bindings')
    definitions = ['(set-option :timeout 3000)',
                   f'(define-fun safe ((n Int)) Bool (and (<= (- {2**63}) n) (<= n {MAX})))']
    for sym in variables:
        definitions.extend([f'(declare-const {sym} Int)',f'(assert (safe {sym}))'])
    env, assumptions, hazards = {}, [], []

    env.update((name,ids[name]) for name in program.params)
    def term(node):
        nonlocal env
        if hasattr(node,'args'):
            helper=helpers[node.token.text]
            args=[term(arg) for arg in node.args]
            outer=env
            env=dict(zip(helper.params,args))
            for name,value in helper.bindings:
                env[name]=term(value)
            for condition in helper.requires:
                hazards.append('(not '+predicate(condition)+')')
            value=term(helper.value)
            env=outer
            return value
        op = node[0].text
        if len(node)==1:
            if op.lstrip('-').isdigit():
                n=int(op)
                return f'(- {-n})' if n<0 else str(n)
            return env[op]
        if op=='if':
            test=predicate(node[1])
            def branch(expr,condition):
                start=len(hazards)
                value=term(expr)
                hazards[start:]=[f'(and {condition} {h})' for h in hazards[start:]]
                return value
            yes=branch(node[2],test)
            no=branch(node[3],f'(not {test})')
            ident='t'+str(len(definitions))
            definitions.append(f'(define-fun {ident} () Int (ite {test} {yes} {no}))')
            return ident
        a,b=map(term,node[1:])
        if op=='/':
            hazards.append(f'(= {b} 0)')
            # SMT integer division floors. APL truncates toward zero.
            q=f'(div (abs {a}) (abs {b}))'
            body=f'(ite (= (< {a} 0) (< {b} 0)) {q} (- {q}))'
        elif op=='min':
            body=f'(ite (<= {a} {b}) {a} {b})'
        elif op=='max':
            body=f'(ite (>= {a} {b}) {a} {b})'
        else:
            body=f'({op} {a} {b})'
        ident='t'+str(len(definitions))
        definitions.append(f'(define-fun {ident} () Int {body})')
        hazards.append(f'(not (safe {ident}))')
        return ident

    def predicate(clause):
        op,left,right=clause
        relation={'==':'=','!=':'distinct'}.get(op.text,op.text)
        return f'({relation} {term(left)} {term(right)})'

    def check(condition,reason,feasible=False):
        script='\n'.join(definitions+[f'(assert {x})' for x in assumptions+[condition]])
        status,model=solve(script,variables)
        if status=='unknown':
            return dict(status='unknown',reason=reason)
        if feasible:
            if status=='unsat':
                return dict(status='inconsistent',reason='no admissible input')
        elif status=='sat':
            return dict(status='disproved',reason=reason,counterexample=model)

    def safety():
        if hazards:
            err=check('(or '+' '.join(hazards)+')','arithmetic trap')
            hazards.clear()
            return err

    for name,node in program.bindings:
        env[name]=ids[name] if name in ids else term(node)
    for clause in program.requires:
        expr=predicate(clause)
        if err:=safety():
            return err
        assumptions.append(expr)
    if err:=safety() or check('true','preconditions',True):
        return err
    env['result']=term(program.value)
    if err:=safety():
        return err
    for clause in program.ensures:
        expr=predicate(clause)
        if err:=safety() or check(f'(not {expr})',f'postcondition line {clause[0].line}'):
            return err
        assumptions.append(expr)
    return dict(status='proved',inputs=inputs,postconditions=len(program.ensures),
                scope='declared contracts and arithmetic safety')
