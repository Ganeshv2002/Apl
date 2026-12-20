"""Matched synthetic business-rule repositories. No arbitrary agent source is executed."""
import ast
import json
from pathlib import Path
import random
import re
import subprocess as sp
import tempfile

ROOT = Path(__file__).resolve().parents[2]
APLC = ROOT/'build/aplc'
ARMS = ('apl','rust','enhanced')
SIZES = [1000,5000,10000,25000,50000,100000,1000]
LIMIT = 1_000_000
# Tuple of original expressions (in topological order), entry and public request.
TASKS = [
    ({'charge':'min(x / 10, 350)'}, 'charge(x)',
     'Policy change. Raise the 10% charge ceiling from 350 to 475 cents.'),
    ({'discount':'x / 100 * 7','net':'x - discount(x)'},'net(x)',
     'Fix net pricing. At 199 cents the 7% discount is 7 instead of 13. Truncate only after computing the percentage. Keep the helper chain.'),
    ({'base_credit':'min(x / 20, 250)','bonus_credit':'0'},'base_credit(x) + bonus_credit(x)',
     'Introduce a loyalty credit across both modules. Raise the base 5% ceiling to 400. Award 2% of spend above 5000 as bonus, capped at 150.'),
    ({'common':'0','retail':'min(x / 8, 800)','partner':'min(x / 8, 800)'},'retail(x) + partner(x)',
     'Refactor the identical retail and partner formulas into common. Both wrappers must delegate directly to common(x). Preserve existing results.'),
    ({'taxable':'max(x - 500, 0)','city':'taxable(x) / 20','region':'taxable(x) / 10'},'city(x) + region(x)',
     'Regression. Both levies must exempt the first 750 cents, never producing negative taxable income. Keep the rates and both callers unchanged.'),
    ({'threshold':'max(x - 250, 0)','cashback':'min(threshold(x) / 25, 150)','settle':'x - cashback(x)'},'settle(x)',
     'Implement the settlement requirement. Deduct 4% cashback on spend above 1000 cents, capped at 425 cents. Keep the three-stage chain.'),
    ({f'plan{i}':f'min(x / {i+2}, {100+i})' for i in range(5)},
     ' + '.join(f'plan{i}(x)' for i in range(5)), '')
]


def request(case, step):
    if case != 7:
        return TASKS[case-1][2]
    plan = step%5
    return (f'Update only plan{plan}. Set its contribution ceiling to {200+step*17} cents '
            f'and divisor to {3+step%7}. Preserve earlier updates to other plans.')


def expected(case, x, step=0):
    if case==1:
        return min(x//10,475)
    if case==2:
        return x-(7*x)//100
    if case==3:
        return min(x//20,400)+min(max(x-5000,0)//50,150)
    if case==4:
        return 2*min(x//8,800)
    if case==5:
        base = max(0,x-750)
        return base//20+base//10
    if case==6:
        return x-min(max(0,x-1000)//25,425)
    if case!=7 or not 0<=step<20:
        raise ValueError('Invalid workload')
    values = [min(x//(i+2),100+i) for i in range(5)]
    for j in range(step+1):
        values[j%5] = min(x//(3+j%7),200+17*j)
    return sum(values)


def inputs(case,step):
    rng = random.Random(1729+case*100+step)
    boundary = [0,1,7,8,99,100,199,249,250,499,500,749,750,751,999,1000,1001,
                3499,3500,4749,4750,4751,4999,5000,5050,6400,8000,11625,12500,999999,LIMIT]
    return boundary+[rng.randint(0,LIMIT) for _ in range(33)]


def expression(text, allowed):
    """Re-emit only bounded integer expression trees. Never pass user text to rustc."""
    if not isinstance(text,str) or len(text)>160 or not re.fullmatch(r'[a-z0-9_ (),+*/-]+',text):
        raise ValueError('Use a short integer expression')
    try:
        tree = ast.parse(text.strip(),mode='eval')
    except SyntaxError as exc:
        raise ValueError('Invalid expression') from exc
    ops = {ast.Add:'+',ast.Sub:'-',ast.Mult:'*',ast.Div:'/'}
    if len(list(ast.walk(tree)))>50:
        raise ValueError('Too many expression nodes')

    def emit(n):
        if type(n)==ast.Constant and type(n.value)==int and 0<=n.value<=LIMIT:
            return str(n.value)
        if isinstance(n,ast.Name) and n.id=='x':
            return 'x'
        if isinstance(n,ast.BinOp) and type(n.op) in ops:
            return f'({emit(n.left)} {ops[type(n.op)]} {emit(n.right)})'
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and not n.keywords:
            name = n.func.id
            if (name in ('min','max') and len(n.args)==2 or name in allowed and len(n.args)==1):
                return name+'('+', '.join(map(emit,n.args))+')'
        raise ValueError('Expected x, integer, arithmetic, min/max or prior helper')
    return emit(tree.body)


def update(case,step,state,patch):
    if not isinstance(patch,dict) or not patch or not patch.keys()<=state.keys():
        raise ValueError('Edit existing helper bodies only')
    permitted = {1:{'charge'},2:{'discount'},3:{'base_credit','bonus_credit'},
                 4:{'common','retail','partner'},5:{'taxable'},6:{'threshold','cashback'},
                 7:{f'plan{step%5}'}}[case]
    if not patch.keys()<=permitted:
        raise ValueError('Edit outside permitted scope')
    result = state.copy()
    for name,text in patch.items():
        result[name] = expression(text,list(state)[:list(state).index(name)])
    if case==4 and any(result[k]!='common(x)' for k in ('retail','partner')):
        raise ValueError('Both wrappers must call common directly')
    if case==6 and 'threshold(x)' not in result['cashback']:
        raise ValueError('Keep threshold dependency')
    return result


def generate(case,state,apl):
    """Exact physical line counts, including metadata and module declarations."""
    ext = 'apl' if apl else 'rs'
    files = {}
    entry = 'main.'+ext
    chunks = []
    for name,body in state.items():
        if apl:
            source = (f'context {{ req "B0{case}" intent "Pricing rule {name}" }}\n'
                      f'fn {name}(x: Int) -> Int {{\n    requires x >= 0\n'
                      f'    requires x <= {LIMIT}\n    return {body}\n}}\n')
        else:
            source = (f'// B0{case} Pricing rule {name}\n'
                      f'pub fn {name}(x: i64) -> i64 {{\n    assert!(x >= 0);\n'
                      f'    assert!(x <= {LIMIT});\n    {body}\n}}\n')
        if case==3:
            module = name.split('_')[0]
            files[module+('.aplm' if apl else '.rs')] = source if apl else 'use super::*;\n'+source
        else:
            chunks.append(source)
    imports = ''
    if case==3:
        imports = ('import base\nimport bonus\n' if apl else
                   'mod base; use base::*;\nmod bonus; use bonus::*;\n')
    formula = TASKS[case-1][1]
    if apl:
        main = (f'fn main() -> Int {{\n    input x = 100\n    requires x >= 0\n'
                f'    requires x <= {LIMIT}\n    return {formula}\n}}\n')
    else:
        imports += 'use std::cmp::{min,max};\n'
        main = ('fn main() {\n    let x: i64 = std::env::args().nth(1).unwrap().parse().unwrap();\n'
                f'    assert!((0..={LIMIT}).contains(&x));\n    println!("{{}}", {formula});\n}}\n')
    size = SIZES[case-1] - sum(s.count('\n') for s in [imports,main,*chunks,*files.values()])
    catalog = []
    for i in range(size//5):
        rate, cap = 2+i%23,100+i%761
        if apl:
            catalog.append(f'fn tariff{i}() -> Int {{\n    let volume = {i+1}\n    let limit = {cap}\n    return min(volume / {rate}, limit)\n}}\n')
        else:
            catalog.append(f'fn tariff{i}() -> i64 {{\n    let volume = {i+1};\n    let limit = {cap};\n    min(volume / {rate}, limit)\n}}\n')
    split = len(catalog)//2
    files[entry] = imports+''.join(catalog[:split]+chunks+catalog[split:])+'\n'*(size%5)+main
    return files


def compile_run(case,state,apl,values):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = generate(case,state,apl)
        for name,text in files.items():
            (root/name).write_text(text)
        binary = root/'program'
        if apl:
            path = root/'main.apl'
            if case==3:
                sp.run([APLC,'focus',path,'B03'],capture_output=True,check=True,timeout=30)
                path = root/'flat.apl'
                path.write_text(''.join(v+'\n' for k,v in files.items() if k.endswith('.aplm'))+
                                re.sub(r'^import .*$', '',files['main.apl'],flags=re.M)+'\n')
            cmd = [APLC,'build',path,'-o',binary]
        else:
            cmd = ['rustc','--edition=2021','-O','-C','overflow-checks=yes','-A','warnings',
                   '--error-format=json',root/'main.rs','-o',binary]
        proc = sp.run(cmd,capture_output=True,timeout=90)
        if proc.returncode:
            if apl:
                try:
                    return [],json.loads(proc.stderr.splitlines()[-1])
                except (IndexError,ValueError):
                    pass
            return [],dict(error='Build failed')
        if apl and json.loads(proc.stdout)['status']!='proved':
            raise ValueError('Missing proof')
        results = []
        for x in values:
            run = sp.run([binary,str(x)],timeout=3,capture_output=True)
            if run.returncode or not re.fullmatch(rb'-?[0-9]+\n',run.stdout):
                return results,dict(error='Runtime failure')
            results.append(int(run.stdout))
        return results,None
