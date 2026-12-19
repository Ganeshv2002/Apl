"""Read-only deterministic work selection. No model calls or external dependencies."""
import csv
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def load():
    rows = list(csv.DictReader((ROOT/'plan/tasks.tsv').read_text().splitlines(), delimiter='\t'))
    source = (ROOT/'docs/checklist.md').read_text()
    items = re.findall(r'^- \[([ x])\] C(\d+) (.+)$', source, re.M)
    checks = {int(i): (mark == 'x', desc) for mark,i,desc in items}
    seen, mapped = set(), []
    for t in rows:
        t['needs'] = [] if t['needs']=='-' else t['needs'].split(',')
        if t['id'] in seen or not set(t['needs']) <= seen:
            raise ValueError('Duplicate or out-of-order task '+t['id'])
        seen.add(t['id'])
        t['checks'] = list(map(int,t['checks'].split(',')))
        mapped.extend(t['checks'])
    if len(items)!=80 or sorted(mapped)!=list(range(1,81)) or set(mapped)!=set(checks):
        raise ValueError('Checklist mapping must be one-to-one')
    return rows, checks


def select(rows, checks, selection='next'):
    done, ready = set(), []
    for t in rows:
        deps = [i for i in t['needs'] if i not in done]
        pending = {f'C{i:02}':checks[i][1] for i in t['checks'] if not checks[i][0]}
        if not deps and not pending:
            done.add(t['id'])
        elif not deps:
            ready.append(t['id'])
        if t['id']==selection or (selection=='next' and ready):
            return dict(t,checks=pending,blocked_by=deps)
    if selection not in ('next','status'):
        raise ValueError('Unknown task')
    return dict(complete=len(done),total=len(rows),ready=ready)


if __name__=='__main__':
    try:
        print(json.dumps(select(*load(),*sys.argv[1:]),sort_keys=True,separators=(',',':')))
    except (ValueError,TypeError) as e:
        sys.exit(str(e))
