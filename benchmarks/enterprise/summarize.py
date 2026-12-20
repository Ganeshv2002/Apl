"""Fail closed on missing trials or usage. Report B07 separately from fresh tasks."""
import json
import math
from pathlib import Path
import sys

from client import MODEL
from workloads import ARMS, SIZES, TASKS, update


def summary(rows):
    expected = {(case,arm,i) for case in range(1,8) for arm in ARMS
                for i in range(20 if case==7 else 1)}
    for row in rows:
        c,arm,i = key = row['case'],row['arm'],row['step']
        if key not in expected or row['model']!=MODEL or row['lines']!=SIZES[c-1]:
            raise ValueError('Unexpected or duplicate trial')
        expected.remove(key)
        if type(row['accepted']) is not bool or not 1<=len(row['turns'])<=4:
            raise ValueError('Bad outcome')
        if not math.isfinite(row['elapsed_ms']) or row['elapsed_ms']<=0:
            raise ValueError('Bad elapsed time')
        for turn in row['turns']:
            usage = turn['usage']
            counts = [usage[k] for k in ('inputTokens','outputTokens','cachedInputTokens')]
            if (any(type(n)!=int or n<0 for n in counts) or counts[0]<counts[2]
                    or not counts[0] or not counts[1]):
                raise ValueError('Incomplete usage')
        final = row['turns'][-1]
        if row['accepted']:
            if final.get('action')!='submit' or final.get('result')!={'passed':67}:
                raise ValueError('Missing independent grading')
            update(c,i,TASKS[c-1][0],final['patch'])
    if expected:
        raise ValueError(f'Missing {len(expected)} trials')
    result = {}
    for name,cases in [('fresh',range(1,7)),('continuous',[7]),('all',range(1,8))]:
        result[name] = {}
        for arm in ARMS:
            group = [r for r in rows if r['arm']==arm and r['case'] in cases]
            turns = [t for r in group for t in r['turns']]
            counts = {k:sum(t['usage'][k] for t in turns)
                      for k in ('inputTokens','outputTokens','cachedInputTokens')}
            tokens = counts['inputTokens']+counts['outputTokens']
            passed = sum(r['accepted'] for r in group)
            elapsed = sum(r['elapsed_ms'] for r in group)
            result[name][arm] = dict(**counts,changes=len(group),accepted=passed,turns=len(turns),
                tokens=tokens,ms=round(elapsed,3),
                tokens_per_accept=round(tokens/passed,2) if passed else None,
                seconds_per_accept=round(elapsed/1000/passed,3) if passed else None)
    return result


if __name__=='__main__':
    folder = Path(sys.argv[1])
    records = [json.loads(line) for p in sorted(folder.glob('*.jsonl'))
               for line in p.read_text().splitlines()]
    print(json.dumps(summary(records),indent=2))
