#!/usr/bin/env python3
"""Proof-backed impact analysis for a proposed APL patch.

For every function a patch can affect, the old and new versions are compared
by the compiler's own verifier. A probe function asserts that both agree, and
Z3 either proves that or returns inputs where they differ. The report also
re-proves contracts, maps affected functions to their requirement metadata,
replays example cases and compares effects. Nothing is written to disk.

Usage: python3 tools/impact.py [--compiler PATH] FILE PATCH.json
       python3 tools/impact.py [--compiler PATH] ORIGINAL.apl EDITED.apl
"""
import argparse
import json
import re
import sys
from pathlib import Path

if __package__:
    from . import agent, project
else:
    import agent
    import project

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apl

PREFIX = 'impact_old_'
PROBE = 'impact_probe'


def masked_spans(source, pattern):
    """Spans of pattern in code, ignoring comments and context strings."""
    return [m.span() for m in re.finditer(pattern, agent.code_only(source))]


def strip_ensures(source):
    # Bodies are expanded at call sites, so postconditions are not needed to
    # compare behaviour, and dropping them keeps a broken ensures elsewhere
    # from hiding the comparison.
    for start, end in reversed(masked_spans(source, rb'\bensures\b.*?(?=\bensures\b|\breturn\b|\n)')):
        source = source[:start] + source[end:]
    return source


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


def rename(code, names):
    if not names:
        return code
    pattern = re.compile(r'\b(' + '|'.join(map(re.escape, sorted(names, key=len, reverse=True))) + r')\b')
    return pattern.sub(lambda m: PREFIX + m.group(1), code)


def old_main_helper(code, inputs, names):
    """Turn the old main into a helper taking its inputs as parameters."""
    header = re.match(r'fn\s+main\s*\(\s*\)\s*->\s*(\w+)\s*(?:effects\s*\{[^}]*\}\s*)?\{', code)
    if not header or not inputs:
        return None
    body = code[header.end():]
    for name in inputs:
        body, count = re.subn(r'\binput\s+' + re.escape(name) + r'\s*=\s*-?\d+', '', body)
        if count != 1:
            return None
    params = ', '.join(f'{n}: Int' for n in inputs)
    return f'fn {PREFIX}main({params}) -> {header.group(1)} {{' + rename(body, names)


def signature_params(card):
    inside = card['signature'][card['signature'].index('(')+1:card['signature'].rindex(')')]
    return inside.strip()


def requires_of(card):
    return [c for c in card['contracts'] if c.startswith('requires ')]


def probe_source(new, old_fns, new_fns, copies, target):
    """New program plus old copies of affected functions and one comparison."""
    names = set(copies)
    block = []
    for name in old_fns:  # old declaration order keeps callees first
        if name in names and name != 'main':
            code = rename(old_fns[name]['code'], names)
            block.append(code)
    if target == 'main':
        helper = old_main_helper(old_fns['main']['code'], old_fns['main']['inputs'], names - {'main'})
        if helper is None:
            return None
        block.append(helper)
    else:
        card = new_fns[target]['card']
        args = ', '.join(new_fns[target]['params'])
        clauses = list(dict.fromkeys(requires_of(card) + requires_of(old_fns[target]['card'])))
        lines = [f'fn {PROBE}({signature_params(card)}) -> {card["returns"]} {{']
        lines += [f'    {c}' for c in clauses]
        lines += [f'    ensures result == {PREFIX}{target}({args})', f'    return {target}({args})', '}']
        block.append('\n'.join(lines))
    if target != 'main':
        # Prove only what the comparison reaches: the target and its dependencies in the
        # new program, the old copies it reaches, and the unchanged helpers those copies call.
        old_reach = ({target} | set(old_fns[target]['card']['dependencies'])) & names
        reach = {target} | set(new_fns[target]['card']['dependencies'])
        for name in old_reach:
            reach |= set(old_fns[name]['card']['dependencies']) - names
        block = [rename(old_fns[n]['code'], names) for n in old_fns if n in old_reach and n != 'main'] + block[-1:]
        kept = '\n\n'.join(new_fns[n]['code'] for n in new_fns if n in reach and n != 'main')
        text = strip_ensures((kept + '\n\n').encode())
        return text + ('\n\n'.join(block) + '\n\nfn main() -> Int {\n    return 0\n}\n').encode()
    text = strip_ensures(new)
    main_start = agent.call(agent.COMPILER, 'deps', text, 'main')['bytes'][0]
    inserted = ('\n\n'.join(block) + '\n\n').encode()
    text = text[:main_start] + inserted + text[main_start:]
    if target == 'main':
        args = ', '.join(old_fns['main']['inputs'])
        text = agent.insert_clauses(agent.COMPILER, text, 'main', 'ensures', [f'result == {PREFIX}main({args})'])
    return text


def compare(compiler, old, new, old_fns, new_fns, copies, target):
    """Prove old and new agree on target, or return a witness where they differ."""
    if target not in old_fns:
        return dict(status='added')
    if target != 'main' and old_fns[target].get('params') != new_fns[target].get('params'):
        return dict(status='signature-changed')
    if target == 'main' and old_fns['main'].get('inputs') != new_fns['main'].get('inputs'):
        return dict(status='signature-changed')
    try:
        source = probe_source(new, old_fns, new_fns, copies, target)
    except ValueError:
        return dict(status='unknown', reason='could not build comparison')
    if source is None:
        return dict(status='unknown', reason='unsupported inputs')
    try:
        agent.call(compiler, 'check', source)
        return dict(status='unchanged')
    except ValueError as error:
        detail = json.loads(str(error))
    probe = 'main' if target == 'main' else PROBE
    if detail.get('code') == 'E012' and detail.get('symbol') == probe:
        witness = detail.get('counterexample') or defaults(old_fns)
        result = dict(status='changed', witness=witness)
        result.update(outputs(compiler, old, new, target, witness, old_fns))
        return result
    if detail.get('code') == 'E011' and PREFIX in detail.get('violated', ''):
        return dict(status='domain-changed', detail=detail.get('violated'))
    # The proof did not finish (usually E018 on deep nonlinear chains). Look for a
    # concrete difference instead; a found input is real evidence, not a proof.
    found = sample(compiler, old, new, target, old_fns, new_fns)
    if found:
        return dict(status='changed', evidence='sampled', **found)
    return dict(status='unknown', reason=detail.get('code'), note=f'no difference in {SAMPLES} sampled inputs')


SAMPLES = 400


def bounds(card, names):
    """Integer ranges from requires clauses like `requires x >= 0` and `requires x <= 9`."""
    lo, hi = {n: -10**6 for n in names}, {n: 10**6 for n in names}
    for clause in requires_of(card):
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
        old_program = program(compiler, strip_ensures(old))
        new_program = program(compiler, strip_ensures(new))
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
    return apl.Parser(source.decode()).from_ir(agent.call(compiler, 'ir', source))


def call_program(prog, symbol, values):
    if symbol == 'main':
        return apl.run(prog, values=[values[k] for k in prog.inputs])
    target = prog.helpers[symbol]
    return apl.run(target, args=[values[k] for k in target.params], helpers=prog.helpers)


def defaults(old_fns):
    # A difference already visible at main's default inputs has no symbolic witness.
    return {m[1]: int(m[2]) for m in re.finditer(r'\binput\s+(\w+)\s*=\s*(-?\d+)', old_fns['main']['code'])}


def evaluate(compiler, source, symbol, values):
    program = apl.Parser(source.decode()).from_ir(agent.call(compiler, 'ir', source))
    if symbol == 'main':
        return apl.run(program, values=[values[k] for k in program.inputs])
    target = program.helpers[symbol]
    return apl.run(target, args=[values[k] for k in target.params], helpers=program.helpers)


def outputs(compiler, old, new, symbol, witness, old_fns):
    try:
        return dict(old=evaluate(compiler, strip_ensures(old), symbol, witness),
                    new=evaluate(compiler, strip_ensures(new), symbol, witness))
    except (apl.Error, KeyError, ValueError, TypeError):
        return {}


def requirement_status(name, behaviour, broken):
    if broken and broken.get('symbol') == name:
        return 'violated'
    return {'changed': 'behaviour-changed', 'unchanged': 'unchanged', 'added': 'new',
            'domain-changed': 'review'}.get(behaviour.get('status'), 'review')


def cases(compiler, entry, new):
    path = project.case_path(entry)
    if not path.exists():
        return []
    failing = []
    for number, line in enumerate(path.read_text().splitlines(), 1):
        case = json.loads(line)
        if 'expected' not in case:
            continue
        try:
            value = evaluate(compiler, strip_ensures(new), case['symbol'], case['inputs'])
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


def impact(compiler, entry, patch=None, edited=None):
    """Impact of a patch, or of an edited copy of entry (a working copy against its original)."""
    agent.COMPILER = compiler
    old = load_source(compiler, entry)
    if edited is not None:
        new = load_source(compiler, edited)
    else:
        validate(patch)
        new = agent.patched(compiler, old, patch)
    old_fns, new_fns = functions(compiler, old), functions(compiler, new)
    changed = sorted(n for n in new_fns if n in old_fns and new_fns[n]['code'] != old_fns[n]['code'])
    added = sorted(set(new_fns) - set(old_fns))
    removed = sorted(set(old_fns) - set(new_fns))
    affected = []
    for name in changed + added:
        for caller in new_fns[name]['card']['recheck']:
            if caller not in affected:
                affected.append(caller)
    affected = [n for n in new_fns if n in affected]  # declaration order
    copies = [n for n in old_fns if n in affected or n in removed]

    try:
        agent.call(compiler, 'check', new)
        proof, broken = dict(status='proved'), None
    except ValueError as error:
        broken = json.loads(str(error))
        proof = dict(status='failed', diagnostic=broken)

    behaviour = {n: compare(compiler, old, new, old_fns, new_fns, copies, n) for n in affected}
    requirements = []
    for name in affected:
        meta = old_fns.get(name, new_fns[name])['context']
        if meta:
            requirements.append(dict(symbol=name, status=requirement_status(name, behaviour[name], broken), **meta))
    effects = {}
    for name in affected:
        if name in old_fns and old_fns[name]['card']['effects'] != new_fns[name]['card']['effects']:
            effects[name] = dict(old=old_fns[name]['card']['effects'], new=new_fns[name]['card']['effects'])
    untouched = [n for n in new_fns if n not in affected]
    visible = behaviour.get('main', {}).get('status')
    if visible == 'changed' and behaviour['main'].get('evidence') == 'sampled':
        visible = 'changed'
    defaults_change = None
    if 'main' in old_fns and 'main' in new_fns:
        try:
            values = defaults(old_fns)
            defaults_change = (call_program(program(compiler, strip_ensures(old)), 'main', values)
                               != call_program(program(compiler, strip_ensures(new)), 'main', values))
        except (apl.Error, KeyError, ValueError):
            pass
    summary = ('no changes' if not (changed or added or removed) else
               'changes program output' if visible == 'changed' else
               'no visible behaviour change (proved)' if visible == 'unchanged' else
               'output impact unknown')
    return dict(summary=summary, default_output_changes=defaults_change, changed=changed, added=added, removed=removed, proof=proof,
                behaviour=behaviour, requirements=requirements, cases_failing=cases(compiler, entry, new),
                effects_changed=effects, not_affected=untouched)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--compiler', default=str(Path(__file__).resolve().parents[1]/'build'/'aplc'))
    parser.add_argument('path', type=Path)
    parser.add_argument('patch', type=Path, help='a PATCH.json, or an edited copy of FILE ending in .apl')
    args = parser.parse_args()
    try:
        if args.patch.suffix == '.apl':
            report = impact(args.compiler, args.path, edited=args.patch)
        else:
            report = impact(args.compiler, args.path, json.loads(args.patch.read_text()))
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
