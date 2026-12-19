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


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler',type=Path,default=Path('build/aplc'))
    commands=parser.add_subparsers(dest='command',required=True)
    context=commands.add_parser('context')
    context.add_argument('file',type=Path)
    context.add_argument('symbol')
    context.add_argument('--bytes',type=int,default=2048)
    args=parser.parse_args()
    compiler=args.compiler.resolve()
    try:
        source=args.file.read_bytes()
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
