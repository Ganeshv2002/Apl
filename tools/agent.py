"""Small, revision-bound agent operations over a single APL source file."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def call(compiler, command, source, *args):
    with tempfile.TemporaryDirectory() as folder:
        snapshot = Path(folder)/'source.apl'
        snapshot.write_bytes(source)
        result = subprocess.run([compiler,command,snapshot,*args],capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode().strip() or 'Compiler request failed')
    return json.loads(result.stdout)


def revision(source):
    return hashlib.sha256(source).hexdigest()


def describe(compiler,source,symbol):
    graph=call(compiler,'deps',source,symbol)
    start,end=graph['return_bytes']
    return dict(revision=revision(source),symbol=symbol,line=graph['line'],
                signature=graph['signature'],calculation=source[start:end].decode(),
                calls=graph['calls'],callers=graph['callers'],effects=graph['effects'],
                recheck=graph['recheck'],contracts=graph['contracts'],
                authored=graph['context'],verification='not-run')


import fcntl
import os
import stat


def candidate(compiler,source,changes):
    if not isinstance(changes,dict) or not changes:
        raise ValueError('Expected nonempty symbol-to-expression map')
    patches=[]
    for name,expression in changes.items():
        if not isinstance(expression,str) or not expression.strip():
            raise ValueError('Replacement expression required')
        data=call(compiler,'deps',source,name)
        start,end=data['return_bytes']
        patches.append((start,end,name,expression.strip().encode()))
    result=bytearray()
    cursor=0
    spans={}
    for start,end,name,value in sorted(patches):
        if start<cursor:
            raise ValueError('Overlapping edits')
        result.extend(source[cursor:start])
        spans[name]=[len(result),len(result)+len(value)]
        result.extend(value)
        cursor=end
    result.extend(source[cursor:])
    updated=bytes(result)
    for name,span in spans.items():
        if call(compiler,'deps',updated,name)['return_bytes']!=span:
            raise ValueError('Replacement escaped the return expression')
    return updated


def edit(compiler,path,patch,apply=False):
    if not isinstance(patch,dict) or set(patch)!={'revision','returns'}:
        raise ValueError('Expected revision and returns')
    directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:
        # Serialize cooperating writers and revalidate just before rename.
        fcntl.flock(directory,fcntl.LOCK_EX)
        original=path.lstat()
        if not stat.S_ISREG(original.st_mode) or original.st_nlink!=1:
            raise ValueError('Expected a regular single-link source file')
        source=path.read_bytes()
        if revision(source)!=patch['revision']:
            raise ValueError('Stale revision')
        updated=candidate(compiler,source,patch['returns'])
        proof=call(compiler,'check',updated)
        if proof.get('status')!='proved':
            raise ValueError('Verification failed')
        if apply:
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                pending=Path(tmp)/'new.apl'
                with pending.open('wb') as handle:
                    handle.write(updated)
                    handle.flush()
                    os.fchmod(handle.fileno(),stat.S_IMODE(original.st_mode)&0o777)
                    os.fsync(handle.fileno())
                if path.lstat().st_ctime_ns!=original.st_ctime_ns or path.read_bytes()!=source:
                    raise ValueError('Source changed during verification')
                os.replace(pending,path)
        return dict(status='applied' if apply else 'preview',revision=revision(updated),
                    symbols=sorted(patch['returns']),proof=proof['status'])
    finally:
        os.close(directory)


def audit(compiler,source,symbol):
    """A surviving alternative counts only with a proved behavioral difference."""
    call(compiler,'check',source)
    card=call(compiler,'deps',source,symbol)
    fn=next(f for f in call(compiler,'ir',source)['functions'] if f['name']==symbol)
    offset=card['return_keyword']
    prefix=source[:offset]+b'ensures result '
    line=prefix.count(b'\n')+1
    column=len(prefix.rsplit(b'\n',1)[-1].decode())+1
    ty=card['returns']
    probes=['0','1'] if ty=='Int' else [ty+'(0)',ty+'(1)']
    probes.extend(fn['params'])
    probes.extend(b[0] for group in fn['groups'] for b in group if '.' not in b[0])
    observations=[]
    for expr in dict.fromkeys(probes):
        record={'alternative':expr}
        observations.append(record)
        try:
            mutant=candidate(compiler,source,{symbol:expr})
            call(compiler,'check',mutant)
        except ValueError as error:
            detail=json.loads(str(error))
            record['status']='rejected' if detail['code'] in ('E011','E012','E033') else 'unknown'
            record['code']=detail['code']
            continue
        # Require a counterexample specifically at this added postcondition.
        probe=prefix+b'== '+expr.encode()+b'\n'+source[offset:]
        try:
            call(compiler,'check',probe)
            record['status']='equivalent'
        except ValueError as error:
            detail=json.loads(str(error))
            if (detail.get('code'),detail.get('line'),detail.get('column'))==('E012',line,column):
                record['status']='survived'
                record['witness']=detail.get('counterexample','concrete defaults')
            else:
                record['status']='unknown'
    verdict='weak' if any(r['status']=='survived' for r in observations) else (
        'inconclusive' if any(r['status']=='unknown' for r in observations) else 'no-witness')
    return dict(symbol=symbol,verdict=verdict,probes=observations)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler',type=Path,default=Path('build/aplc'))
    commands=parser.add_subparsers(dest='command',required=True)
    context=commands.add_parser('context')
    context.add_argument('file',type=Path)
    context.add_argument('symbol')
    context.add_argument('--bytes',type=int,default=2048)
    patch=commands.add_parser('edit')
    patch.add_argument('file',type=Path)
    patch.add_argument('patch',type=Path)
    patch.add_argument('--apply',action='store_true')
    audit_cmd=commands.add_parser('audit')
    audit_cmd.add_argument('file',type=Path)
    audit_cmd.add_argument('symbol')
    args=parser.parse_args()
    compiler=args.compiler.resolve()
    try:
        if args.command=='edit':
            print(json.dumps(edit(compiler,args.file,json.loads(args.patch.read_text()),args.apply)))
            return 0
        source=args.file.read_bytes()
        if args.command=='audit':
            print(json.dumps(audit(compiler,source,args.symbol),separators=(',',':')))
            return 0
        if args.command=='context':
            result=describe(compiler,source,args.symbol)
            wire=json.dumps(result,separators=(',',':'),ensure_ascii=False)
            if len(wire.encode())+1>args.bytes:
                raise ValueError('Context exceeds byte budget. Increase --bytes.')
            print(wire)
            return 0
    except (ValueError,OSError) as exc:
        print(json.dumps({'error':str(exc)}),file=sys.stderr)
        return 1


if __name__=='__main__':
    sys.exit(main())
