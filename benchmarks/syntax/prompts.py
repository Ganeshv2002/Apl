"""Replay one-shot prompt construction offline. Never send a model request."""
import json
from pathlib import Path
from statistics import median
import subprocess as sp
from time import perf_counter_ns

from run import FIX, tokens, variant
from sessions import load, prompt


def render(task, mode, guide, header):
    fields = {k: task[k] for k in ('request', 'inputs', 'examples')}
    rust = mode == 'rust'
    src = (FIX / (task['id'] + ('.rs' if rust else '.apl'))).read_text()
    if guide:
        fields['guide'] = guide
    fields['rust_edition_2021' if rust else 'apl'] = (
        src if rust or mode == 'short' else variant(src, mode))
    return header+'\n'+json.dumps(fields, separators=(',', ':'))


def measure():
    tasks = load()['pilot'][1:]
    rust = [prompt(t, 'rust', None) for t in tasks]
    header = rust[0].split('\n', 1)[0]
    short = sp.check_output(['build/aplc', 'help', 'arithmetic'], text=True)
    guides = {'rust': '', 'original': Path('docs/agent-quickstart.md').read_text(),
              'short': short, 'range': short}
    result = {}
    for mode, guide in guides.items():
        times = []
        for i in range(10):
            start = perf_counter_ns()
            prompts = [render(t, mode, guide, header) for t in tasks]
            elapsed = (perf_counter_ns()-start)/1e6
            if i >= 2:
                times.append(elapsed)
        if mode == 'rust' and prompts != rust:
            raise ValueError('Rust prompt drift')
        counts = [tokens(p) for p in prompts]
        result[mode] = dict(tokens=counts, total=sum(counts), median_render_ms=median(times))
    return result


if __name__ == '__main__':
    print(json.dumps(measure(), indent=2))
