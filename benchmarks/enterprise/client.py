"""Read-only, ephemeral Codex sessions with metered, host-mediated tools."""
import json
import subprocess as sp
import tempfile

MODEL = 'gpt-6.3-astra'


class Client:
    def __enter__(self):
        self.cwd = tempfile.TemporaryDirectory()
        self.p = sp.Popen(['codex','app-server','-c','project_doc_max_bytes=0',
                           '-c','features.shell_tool=false'], cwd=self.cwd.name, text=True,
                          stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL)
        self.seq = 0
        try:
            self.send('initialize', clientInfo=dict(name='aplbench',version='1'))
            t = self.send('thread/start',model=MODEL,ephemeral=True,sandbox='read-only',
                          approvalPolicy='never',cwd=self.cwd.name)
            if t['model'] != MODEL:
                raise ValueError('Model mismatch')
            self.thread = t['thread']['id']
            self.previous = {}
            return self
        except BaseException:
            self.close()
            raise

    def close(self):
        self.p.terminate()
        try:
            self.p.communicate(timeout=5)
        except sp.TimeoutExpired:
            self.p.kill()
            self.p.communicate()
        self.cwd.cleanup()

    def __exit__(self,*exc):
        self.close()

    def events(self):
        for line in self.p.stdout:
            event = json.loads(line)
            if 'id' in event and 'method' in event:
                raise ValueError('Unexpected tool or approval request')
            yield event
        raise RuntimeError('Server closed the pipe')

    def send(self,method,**params):
        self.seq += 1
        self.p.stdin.write(json.dumps(dict(id=self.seq,method=method,params=params))+'\n')
        self.p.stdin.flush()
        for event in self.events():
            if event.get('id') == self.seq:
                if 'error' in event:
                    raise ValueError(event['error'])
                return event['result']

    def turn(self,prompt):
        turn = self.send('turn/start',threadId=self.thread,input=[dict(type='text',text=prompt)])
        ident = turn['turn']['id']
        total, answer = None, None
        for event in self.events():
            method, data = event.get('method'),event.get('params',{})
            if method == 'thread/tokenUsage/updated' and data['turnId']==ident:
                total = data['tokenUsage']['total']
            if method == 'item/completed' and data['turnId']==ident:
                item = data['item']
                if item['type']=='agentMessage':
                    answer = item['text']
                elif item['type'] not in ('userMessage','reasoning','contextCompaction'):
                    raise ValueError(item['type'])
            if method=='turn/completed' and data['turn']['id']==ident:
                if data['turn']['status']!='completed' or total is None or answer is None:
                    raise RuntimeError(('Missing usage or incomplete turn',data['turn'].get('error')))
                usage = {k:total[k]-self.previous.get(k,0)
                         for k in ('inputTokens','outputTokens','cachedInputTokens')}
                if min(usage.values())<0 or usage['inputTokens']<usage['cachedInputTokens']:
                    raise ValueError('Inconsistent metering')
                self.previous = total
                return answer,usage
