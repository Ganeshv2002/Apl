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
    original=call(compiler,'spans',source,*changes)
    for name,expression in changes.items():
        if not isinstance(expression,str) or not expression.strip():
            raise ValueError('Replacement expression required')
        start,end=original[name]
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
    actual=call(compiler,'spans',updated,*changes)
    for name,span in spans.items():
        if actual[name]!=span:
            raise ValueError('Replacement escaped the return expression')
    return updated


import re

KINDS=('functions','returns','requires','ensures')


def code_only(text):
    """Blank out line comments and context strings, keeping offsets."""
    return re.sub(rb'//[^\n]*|"[^"\n]*"',lambda m:b' '*len(m.group()),text)


def insert_clauses(compiler,source,name,keyword,clauses):
    """Add contract clauses in grammar order: requires before ensures before return."""
    if not isinstance(clauses,list) or not clauses or not all(isinstance(c,str) and c.strip() for c in clauses):
        raise ValueError(f'Expected a nonempty list of {keyword} clauses for {name}')
    if any(re.search(r'\b(?:fn|requires|ensures|return|let|input|concurrent)\b|//', c) for c in clauses):
        raise ValueError('Expected a predicate without declarations or comments')
    card=call(compiler,'deps',source,name)
    start,ret=card['bytes'][0],card['return_keyword']
    at=ret
    if keyword=='requires':
        found=re.search(rb'\bensures\b',code_only(source[start:ret]))
        if found:
            at=start+found.start()
    line_start=source.rfind(b'\n',0,at)+1
    indent=source[line_start:at]
    text=[f'{keyword} {c.strip()}'.encode() for c in clauses]
    if indent.strip()==b'':
        added=b''.join(t+b'\n'+indent for t in text)
    else:
        added=b' '.join(text)+b' '
    return source[:at]+added+source[at:]


def replace_function(compiler,source,name,text):
    if not isinstance(text,str) or not text.strip().startswith('fn '):
        raise ValueError(f'Expected a complete fn declaration for {name}')
    start,end=call(compiler,'deps',source,name)['bytes']
    updated=source[:start]+text.strip().encode()+source[end:]
    if call(compiler,'deps',updated,name)['bytes']!=[start,start+len(text.strip().encode())]:
        raise ValueError(f'Replacement must still declare {name}')
    return updated


def patched(compiler,source,patch):
    """Apply whole-function replacements, return expressions, then added clauses."""
    for name,text in patch.get('functions',{}).items():
        source=replace_function(compiler,source,name,text)
    if patch.get('returns'):
        source=candidate(compiler,source,patch['returns'])
    for keyword in ('requires','ensures'):
        for name,clauses in patch.get(keyword,{}).items():
            source=insert_clauses(compiler,source,name,keyword,clauses)
    return source


def edit(compiler,path,patch,apply=False):
    """Verified, atomic patch. revision is optional: give it to reject stale edits."""
    if not isinstance(patch,dict) or not set(patch)<=set(KINDS)|{'revision'} or not set(patch)&set(KINDS):
        raise ValueError('Expected any of functions, returns, requires, ensures and an optional revision')
    for kind in KINDS:
        if kind in patch and (not isinstance(patch[kind],dict) or not patch[kind]):
            raise ValueError(f'Expected a nonempty symbol map for {kind}')
    directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:
        # Serialize cooperating writers and revalidate just before rename.
        fcntl.flock(directory,fcntl.LOCK_EX)
        original=path.lstat()
        if not stat.S_ISREG(original.st_mode) or original.st_nlink!=1:
            raise ValueError('Expected a regular single-link source file')
        source=path.read_bytes()
        if 'revision' in patch and revision(source)!=patch['revision']:
            raise ValueError('Stale revision')
        updated=patched(compiler,source,patch)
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
        symbols=sorted({n for kind in KINDS for n in patch.get(kind,{})})
        return dict(status='applied' if apply else 'preview',revision=revision(updated),
                    symbols=symbols,proof=proof['status'],symbolic_inputs=proof['symbolic_inputs'])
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
    result=dict(symbol=symbol,verdict=verdict,probes=observations)
    if verdict=='weak':
        survivors=[r['alternative'] for r in observations if r['status']=='survived']
        result['suggestions']=suggest(compiler,source,symbol,card,fn,survivors)
        result['actionable']=bool(result['suggestions'])
        if not result['suggestions']:
            result['note']='No simple stronger clause found. Add an exact ensures or an independent test if the alternatives matter.'
    return result


def suggest(compiler,source,symbol,card,fn,survivors):
    """Stronger ensures clauses that the current code proves and that reject surviving mutants."""
    start,end=card['return_bytes']
    calculation=source[start:end].decode()
    candidates=[]
    if card['returns']=='Int':
        candidates.append('result >= 0')
        for p in fn['params']:
            if '.' not in p:
                candidates.extend([f'result <= {p}',f'result >= {p}'])
    candidates.append(f'result == {calculation}')
    found=[]
    for clause in dict.fromkeys(candidates):
        try:
            strengthened=insert_clauses(compiler,source,symbol,'ensures',[clause])
            call(compiler,'check',strengthened)
        except ValueError:
            continue
        kills=[]
        for alternative in survivors:
            try:
                call(compiler,'check',candidate(compiler,strengthened,{symbol:alternative}))
            except ValueError:
                kills.append(alternative)
        if kills:
            entry=dict(ensures=clause,rejects=kills)
            if clause.startswith('result == '):
                entry['caution']='Restates the implementation. Pair it with an independent test.'
            found.append(entry)
    found.sort(key=lambda e:(-len(e['rejects']),'caution' in e))
    return found[:3]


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
        try:
            detail=json.loads(str(exc))
        except ValueError:
            detail=str(exc)
        print(json.dumps({'error':detail}),file=sys.stderr)
        return 1


if __name__=='__main__':
    sys.exit(main())
