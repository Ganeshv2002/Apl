"""Export just one public task to a fresh directory for an external agent."""
from pathlib import Path
import argparse
import json
if __package__:
    from .pilot import ROOT, load
else:
    from pilot import ROOT, load


def export(task, arm, dest):
    spec = load()
    row = next((r for r in spec['pilot'] if r['id']==task),None)
    if not row or arm not in ('apl','rust'):
        raise ValueError('Expected P01..P06 and apl or rust')
    name = task+('.apl' if arm=='apl' else '.rs')
    dest.mkdir(exist_ok=False)
    (dest/name).write_bytes((ROOT/'fixtures'/name).read_bytes())
    instructions = dict(task=task,source=name,request=row['request'],examples=row['examples'],
                        editable=[name] if row['editable'] else [],limits=spec['limits'])
    (dest/'task.json').write_text(json.dumps(instructions,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task')
    parser.add_argument('arm')
    parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    export(args.task,args.arm,args.destination)
