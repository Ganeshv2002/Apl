"""One-shot patch sessions outside A05. Never execute a submission here."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.pilot import load

ARMS = ['native', 'claude', 'rust', 'enhanced']
MODEL = 'gpt-6.3-astra'
FIX = Path('benchmarks/agent/fixtures')
WRAPPER = '''
fn main() {
    let v: Vec<i64> = std::env::args().skip(1).map(|s| s.parse().unwrap()).collect();
    println!("{}", solve(ARGS));
}
'''


def rust_build(src, folder, arity):
    path = folder/'case.rs'
    path.write_text(src + WRAPPER.replace('ARGS', ','.join(f'v[{k}]' for k in range(arity))))
    return sp.run(['rustc', '--edition=2021', '-C', 'overflow-checks=yes', '--error-format=json',
                   path, '-o', folder/'run'], text=True, capture_output=True, timeout=30)


def enhanced(src, task):
    functions = dict(re.findall(r'fn (\w+)\([^)]*\) -> i64 \{([^}]+)\}', src))
    callers = {f: [name for name, body in functions.items()
                   if re.search(r'\b'+f+r'\(', body)] for f in functions}
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        build = rust_build(src, folder, len(task['inputs']))
        build.check_returncode()
        warnings = [json.loads(line)['message'] for line in build.stderr.splitlines()]
        failures = []
        for args, expected in task['examples']:
            run = sp.run([folder/'run', *map(str, args)], capture_output=True, timeout=3)
            if run.returncode or run.stdout != f'{expected}\n'.encode():
                failures.append([args, 'panic' if run.returncode else int(run.stdout)])
    return dict(callers=callers, diagnostics=warnings, failing_examples_actual=failures)


def prompt(task, arm, claude):
    apl = arm in ('native', 'claude')
    root = claude if arm == 'claude' else ROOT
    file = FIX/(task['id']+('.apl' if apl else '.rs'))
    src = (ROOT/file).read_text()
    data = {key: task[key] for key in ('request', 'inputs', 'examples')}
    if apl:
        if (root/file).read_text() != src:
            raise ValueError('Starter mismatch')
        data['guide'] = (root/'docs/agent-quickstart.md').read_text()
        cards = []
        for name in re.findall(r'^fn (\w+)', src, re.M):
            cmd = (['build/aplc', 'card', file, name, 'impl'] if arm == 'native'
                   else [sys.executable, 'tools/agent.py', 'context', file, name])
            cards.append(json.loads(sp.check_output(cmd, cwd=root)))
        data['functions'] = cards
        if arm == 'claude':
            data['bindings'] = re.findall(r'^    (?:let|input) .*', src, re.M)
    else:
        data['rust_edition_2021'] = src
        if arm == 'enhanced':
            data['analysis'] = enhanced(src, task)
    return ('Complete the requested edit autonomously. All needed context follows. '
            'Do not use tools. The harness applies your patch and checks it independently. '
            'Preserve contracts, signatures, helpers and unrelated code. '
            'Reply only with a JSON array of [exact old substring, replacement] string pairs, '
            'applied in order to the starter source. Each pair replaces ALL occurrences. '
            'Use minimal expressions or subexpressions. No markdown.\n'
            +json.dumps(data, separators=(',', ':')))


def decode(events):
    messages, usage = [], []
    for line in events.splitlines():
        event = json.loads(line)
        if event['type'] == 'item.completed':
            if event['item']['type'] == 'agent_message':
                messages.append(event['item']['text'])
            elif event['item']['type'] != 'reasoning':
                raise ValueError(event['item']['type'])
        if event['type'] == 'turn.completed':
            usage.append(event['usage'])
    if len(usage) != 1 or not messages:
        raise ValueError('Missing final response or usage')
    return usage[0], messages[-1]


def collect(task, arm, claude):
    start = time.perf_counter_ns()
    request = prompt(task, arm, claude)
    prepared = time.perf_counter_ns()
    with tempfile.TemporaryDirectory() as tmp:
        proc = sp.run(['codex', 'exec', '-m', MODEL, '-c', 'project_doc_max_bytes=0',
                       '-c', 'features.shell_tool=false', '--ephemeral', '--skip-git-repo-check',
                       '--sandbox', 'read-only', '--json', '-'], cwd=tmp, input=request,
                      text=True, capture_output=True, timeout=180)
    end = time.perf_counter_ns()
    proc.check_returncode()
    usage, answer = decode(proc.stdout)
    return dict(task=task['id'], arm=arm, model=MODEL, usage=usage, answer=answer,
                prompt_sha256=hashlib.sha256(request.encode()).hexdigest(),
                setup_ms=(prepared-start)/1e6, agent_ms=(end-prepared)/1e6)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('claude', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    tasks = load()['pilot'][1:]
    with args.output.open('x') as out:
        for i, task in enumerate(tasks):
            for arm in ARMS[i%4:]+ARMS[:i%4]:
                row = collect(task, arm, args.claude.resolve())
                print(json.dumps(row), file=out, flush=True)
                print(row['task'], arm, row['agent_ms'], flush=True)


if __name__ == '__main__':
    main()
