"""Rebuild each initial prompt offline, verify its logged hash and count its text."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import tiktoken

from live import GUIDE, PUBLIC, Workspace
from workloads import expected, request, update
from summarize import summary


def audit(rows):
    summary(rows)
    enc = tiktoken.get_encoding('o200k_base')
    report = []
    for case,arm in sorted({(r['case'],r['arm']) for r in rows}):
        with tempfile.TemporaryDirectory() as d:
            ws = Workspace(case,arm,Path(d))
            try:
                for row in sorted((r for r in rows if r['case']==case and r['arm']==arm),
                                  key=lambda r:r['step']):
                    step = row['step']
                    message = dict(task=request(case,step),change=step+1,
                        public=[[x,expected(case,x,step)] for x in PUBLIC])
                    if not step:
                        message.update(guide=GUIDE,language='APL' if ws.apl else 'Rust',source=ws.context())
                    if arm=='enhanced':
                        message['bounded_check'] = ws.check(ws.state,step,False)
                    prompt = json.dumps(message,separators=(',',':'))
                    if hashlib.sha256(prompt.encode()).hexdigest()!=row['turns'][0]['prompt_sha256']:
                        raise ValueError((case,arm,step,'Prompt drift'))
                    report.append(dict(case=case,arm=arm,step=step,tokens=len(enc.encode_ordinary(prompt))))
                    if row['accepted']:
                        ws.state = update(case,step,ws.state,row['turns'][-1]['patch'])
                        ws.refresh()
            finally:
                ws.close()
    return report


if __name__=='__main__':
    print(json.dumps(audit([json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()])))
