"""Frozen differential oracle for the original A05 subset only."""
from pathlib import Path

from apl import Call
from reference_parser import NAME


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
        runtime = (Path(__file__).resolve().parents[1]/'compiler').joinpath('inputs.rs.txt').read_text()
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
