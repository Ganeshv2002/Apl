"""Validate frozen public inputs and prepare a balanced, offline trial schedule."""
import argparse
from collections import Counter
import hashlib
import itertools
import json
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[1] / 'benchmarks/agent'
PIN = '698a3e908cd50a3b2669a7949f97880da390ac1490a46ba1488d1e89458a9830'


def load(root=ROOT):
    data = (root/'manifest.json').read_bytes()
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError('Manifest differs from frozen revision')
    spec = json.loads(data)
    for task in spec['pilot']:
        for relative, digest in task['fixtures'].items():
            file = root/relative
            if file.resolve() != root.resolve()/relative or hashlib.sha256(file.read_bytes()).hexdigest() != digest:
                raise ValueError('Invalid fixture '+relative)
    return spec


def schedule(spec):
    # Each task sees all six permutations across the two families and three repeats.
    rng = random.Random(spec['seed'])
    tasks = list(spec['pilot'])
    rng.shuffle(tasks)
    for task in tasks:
        orders = list(itertools.permutations(spec['arms']))
        rng.shuffle(orders)
        for family in range(spec['families']):
            for repeat in range(spec['repetitions']):
                pair = f"{task['id']}-f{family+1}-r{repeat+1}"
                for position, arm in enumerate(orders.pop(), 1):
                    ext = 'apl' if arm == 'apl' else 'rs'
                    source = f"fixtures/{task['id']}.{ext}"
                    yield dict(run=pair+'-'+arm, pair=pair, task=task['id'], arm=arm,
                               family=family+1, position=position, source=source,
                               editable=[source] if source in task['editable'] else [])


def within_limits(usage, limits):
    return (isinstance(usage, dict) and usage.keys() == limits.keys()
            and all(type(v) is int and 0 <= v <= limits[k] for k,v in usage.items()))


def grade_edit(job, changed, checks, expected, observed, usage, limits):
    """Pure decision on trusted evaluator observations. Never accept worker reports."""
    if not job['editable'] or changed != job['editable']:
        return 'scope'
    if not within_limits(usage, limits):
        return 'budget'
    required = {'fresh_build', 'contract_intact', 'tests_complete', 'structure_intact'}
    if checks.keys() != required or any(v is not True for v in checks.values()):
        return 'validation'
    if not expected or len(observed) != len(expected):
        return 'incomplete'
    for want, got in zip(expected, observed):
        if type(want) is not int or type(got) is not int or got != want:
            return 'incorrect'
    return 'accepted'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schedule', action='store_true')
    args = parser.parse_args()
    spec = load()
    jobs = list(schedule(spec))
    if args.schedule:
        for job in jobs:
            print(json.dumps(job, sort_keys=True))
    else:
        print(json.dumps(dict(status='validated', trials=len(jobs),
                              by_task=Counter(j['task'] for j in jobs),
                              service_specs=len(spec['service_specs']), launched=0)))


if __name__ == '__main__':
    main()
