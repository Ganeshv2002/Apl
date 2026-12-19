"""Aggregate normalized, non-sensitive trial records. Read JSON Lines from stdin."""
from collections import Counter
import json
import re
import sys

LABELS = {'run','agent','arm','task','revision','outcome','friction'}
COUNTS = {'input_tokens','output_tokens','repairs','repeated_reads'}
OUTCOMES = {'accepted','failed','timeout','invalid'}
FRICTION = {'none','search','syntax','types','stale','proof','runtime','tool','test','other'}


def summarize(records):
    seen, groups = set(), {}
    for row in records:
        if not isinstance(row,dict) or set(row)!=LABELS|COUNTS:
            raise ValueError('Unexpected record schema')
        if any(not isinstance(row[k],str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,96}',row[k]) for k in LABELS):
            raise ValueError('Only short identifiers are allowed')
        if row['outcome'] not in OUTCOMES or row['friction'] not in FRICTION:
            raise ValueError('Unknown outcome or friction')
        for k in COUNTS:
            if row[k] is None and k.endswith('_tokens'):
                continue
            if type(row[k]) is not int or row[k]<0:
                raise ValueError('Invalid count')
        if row['run'] in seen:
            raise ValueError('Duplicate run')
        seen.add(row['run'])
        key = (row['revision'],row['agent'],row['arm'],row['task'])
        g = groups.setdefault(key,dict(runs=0,accepted=0,repairs=0,repeated_reads=0,
                                        tokens=0,friction=Counter(),outcomes=Counter()))
        g['runs'] += 1
        g['accepted'] += row['outcome']=='accepted'
        g['outcomes'][row['outcome']] += 1
        g['friction'][row['friction']] += 1
        for field in ['repairs','repeated_reads']:
            g[field] += row[field]
        for field in ['input_tokens','output_tokens']:
            if row[field] is None:
                g['tokens'] = None
            elif g['tokens'] is not None:
                g['tokens'] += row[field]
    result=[]
    for (rev,agent,arm,task), g in sorted(groups.items()):
        per = g['tokens']/g['accepted'] if g['accepted'] and g['tokens'] is not None else None
        result.append(dict(g,revision=rev,agent=agent,arm=arm,task=task,tokens_per_accept=per))
    return result


if __name__=='__main__':
    try:
        print(json.dumps(summarize(json.loads(x) for x in sys.stdin),sort_keys=True,separators=(',',':')))
    except ValueError as e:
        sys.exit(str(e))
