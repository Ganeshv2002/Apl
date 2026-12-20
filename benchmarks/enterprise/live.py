"""Opt-in B01–B07 live runner. No agent shell, filesystem or raw code execution."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import tempfile
import time

from client import Client, MODEL
from workloads import APLC, ARMS, TASKS, SIZES, generate, update, expected, inputs, compile_run, request

PUBLIC = [199, 5250, 21000]
GUIDE = """Maintain the pricing code. All amounts are cents, x is in 0..1000000.
Keep all signatures, contracts, helpers, unrelated code and the entry point.
The host edits return expressions only. Use x, integers, + - * / (truncating),
min(a,b), max(a,b), or earlier helpers. Reply with exactly one JSON object.
Actions are {"read":"symbol"}, {"check":{"symbol":"expression"}} to preview
on public examples, or {"submit":{"symbol":"expression"}} to finish.
Include all replacements for the current change together. Each action uses
the last accepted source as its base. Do not use shell or other tools.
You have up to four replies per change. Submit as soon as ready."""


class Workspace:
    def __init__(self,case,arm,root):
        self.case, self.arm, self.root = case,arm,root
        self.apl = arm=='apl'
        self.state = TASKS[case-1][0].copy()
        self.worker = None
        self.refresh()

    def refresh(self):
        self.files = generate(self.case,self.state,self.apl)
        for name,src in self.files.items():
            (self.root/name).write_text(src)
        if self.apl and not self.worker:
            self.worker = sp.Popen([APLC,'session',self.root/'main.apl'],text=True,
                                   stdin=sp.PIPE,stdout=sp.PIPE)

    def close(self):
        if self.worker:
            self.worker.communicate('quit\n',timeout=5)

    def context(self, name=None):
        tag = f'B0{self.case}'
        if name is not None and (not isinstance(name,str) or not re.fullmatch('[a-z0-9_]{1,50}',name)):
            raise ValueError('Invalid symbol')
        if self.apl:
            self.worker.stdin.write(('card '+name+' impl' if name else 'focus '+tag)+'\n')
            self.worker.stdin.flush()
            data = json.loads(self.worker.stdout.readline())
            if data.get('status')=='error':
                raise ValueError('Unknown symbol')
            for card in data.get('cards',{}).values():
                if 'file' in card:
                    card['file'] = Path(card['file']).name
            return data
        # Rust text search uses actual definitions in the generated, brace-flat grammar.
        hits = {}
        for file,source in self.files.items():
            for m in re.finditer(r'(?m)^(?:// (.+)\n)?(?:pub )?fn (\w+)\([^\n]*\n(?:    [^\n]*\n)+}', source):
                symbol = m[2]
                if (symbol==name if name else tag in (m[1] or '') or symbol=='main'):
                    hits[symbol]=dict(file=file,code=m[0])
        if not hits:
            raise ValueError('Unknown symbol')
        if self.arm=='enhanced':
            for symbol,hit in hits.items():
                hit['callers'] = [k for k,v in self.state.items() if symbol+'(' in v]
                if symbol+'(' in TASKS[self.case-1][1]:
                    hit['callers'].append('main')
        return hits

    def check(self,state,step,final):
        values = PUBLIC + (inputs(self.case,step) if final else [])
        results,error = compile_run(self.case,state,self.apl,values)
        if error:
            return dict(error=error)
        for i,(x,y) in enumerate(zip(values,results,strict=True)):
            target = expected(self.case,x,step)
            if y!=target:
                if i>=len(PUBLIC):
                    return dict(hidden_failure=True)
                return dict(x=x,actual=y,expected=target)
        return dict(passed=len(values))


def change(client,ws,step,start):
    case, arm = ws.case,ws.arm
    record = dict(case=case,step=step,arm=arm,model=MODEL,lines=SIZES[case-1],
                  turns=[],accepted=False)
    begin = time.perf_counter()
    # Match the initial query across languages. Later B07 turns retain the
    # project and agent history and may request a fresh symbol at any time.
    message = dict(task=request(case,step), change=step+1,
                   public=[[x,expected(case,x,step)] for x in PUBLIC])
    if not step:
        message.update(guide=GUIDE,language='APL' if ws.apl else 'Rust',source=ws.context())
    if arm=='enhanced':
        message['bounded_check'] = ws.check(ws.state,step,False)
    record['prepare_ms'] = round(1000*(time.perf_counter()-begin),3)
    for i in range(4):
        prompt = json.dumps(message,separators=(',',':'))
        tick = time.perf_counter()
        answer,usage = client.turn(prompt)
        turn = dict(usage=usage,agent_ms=round(1000*(time.perf_counter()-tick),3),
                    prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
        record['turns'].append(turn)
        tick = time.perf_counter()
        try:
            action = json.loads(answer)
            if not isinstance(action,dict) or len(action)!=1:
                raise ValueError('Expected one action')
            op,value = next(iter(action.items()))
            if op not in ('read','check','submit'):
                raise ValueError('Unknown action')
            turn['action'] = op
            if op=='read':
                message = ws.context(value)
            else:
                proposed = update(case,step,ws.state,value)
                turn['patch'] = value
                message = ws.check(proposed,step,op=='submit')
                turn['result'] = message
                if op=='submit' and 'passed' in message:
                    ws.state = proposed
                    ws.refresh()
                    record['accepted'] = True
                if op=='submit' and 'hidden_failure' in message:
                    break
        except ValueError as exc:
            message = dict(error=str(exc)[:200])
            turn['error'] = message['error']
        finally:
            turn['tool_ms'] = round(1000*(time.perf_counter()-tick),3)
        if record['accepted']:
            break
        message = dict(feedback=message,remaining=3-i)
    record['elapsed_ms'] = round(1000*(time.perf_counter()-start),3)
    return record


def run(case,arm,dest):
    start = time.perf_counter()
    with dest.open('x') as output,tempfile.TemporaryDirectory() as d:
        ws = Workspace(case,arm,Path(d))
        try:
            with Client() as client:
                for step in range(20 if case==7 else 1):
                    row = change(client,ws,step,start)
                    print(json.dumps(row,separators=(',',':')),file=output,flush=True)
                    print(case,arm,step,row['accepted'],row['elapsed_ms'],flush=True)
                    start = time.perf_counter()
        finally:
            ws.close()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('case',type=int,choices=range(1,8))
    p.add_argument('arm',choices=ARMS)
    p.add_argument('dest',type=Path)
    args = p.parse_args()
    run(args.case,args.arm,args.dest)
