"""Replay trusted JSONL events against the frozen schedule. No model calls."""
from collections import defaultdict
import json
import sys

if __package__:
    from .experience import summarize
    from .pilot import load, schedule, PIN
else:
    from experience import summarize
    from pilot import load, schedule, PIN


def replay(events, jobs, limits):
    index = {j['run']: j for j in jobs}
    grouped = defaultdict(dict)
    for event in events:
        name, seq = event['run'], event['seq']
        if name not in index or type(seq) is not int or seq < 0 or seq in grouped[name]:
            raise ValueError('Unknown job or invalid event sequence')
        grouped[name][seq] = event
    if grouped.keys() != index.keys():
        raise ValueError('Incomplete trial set')
    records = []
    models = {}
    for name, job in sorted(index.items()):
        stream = grouped[name]
        if sorted(stream) != list(range(len(stream))):
            raise ValueError('Event gap')
        end = stream[len(stream)-1]
        if set(end) != {'run','seq','agent','outcome','friction','elapsed_ms'}:
            raise ValueError('Expected terminal event')
        if models.setdefault(job['family'],end['agent']) != end['agent']:
            raise ValueError('Model changed within family')
        if type(end['elapsed_ms']) is not int or end['elapsed_ms'] < 0:
            raise ValueError('Invalid duration')
        counts = dict(input_tokens=0,output_tokens=0,repairs=0,repeated_reads=0,calls=0)
        for seq in range(len(stream)-1):
            event = stream[seq]
            if set(event) != {'run','seq',*counts}:
                raise ValueError('Unexpected usage fields')
            for key in counts:
                value = event[key]
                if value is None and key.endswith('_tokens'):
                    counts[key] = None
                elif type(value) is not int or value < 0:
                    raise ValueError('Invalid usage')
                elif counts[key] is not None:
                    counts[key] += value
        if len(stream)==1 and end['outcome']=='accepted':
            raise ValueError('Acceptance without usage events')
        if len(stream)==1:
            counts['input_tokens']=counts['output_tokens']=None
        calls = counts.pop('calls')
        tokens = (counts['input_tokens'] or 0)+(counts['output_tokens'] or 0)
        over = (tokens>limits['tokens'] or calls>limits['calls'] or
                counts['repairs']>limits['repairs'] or end['elapsed_ms']>1000*limits['seconds'])
        if over and end['outcome']=='accepted':
            raise ValueError('Accepted job exceeded budget')
        records.append(dict(run=name,revision=PIN,agent=end['agent'],arm=job['arm'],
                            task=job['task'],outcome=end['outcome'],friction=end['friction'],**counts))
    if len(set(models.values())) != len(models):
        raise ValueError('Distinct model identifiers required')
    per_task = summarize(records)
    edits = summarize(dict(r,task='edits') for r in records if r['task']!='P01')
    return dict(per_task=per_task,edits=edits)


if __name__ == '__main__':
    spec = load()
    report = replay((json.loads(line) for line in sys.stdin),schedule(spec),spec['limits'])
    print(json.dumps(report,sort_keys=True))
