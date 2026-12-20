"""Store short, revision-bound project notes outside the checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys


def request(compiler, entry, key, *, query=None, note=None, home=None):
    if not key.strip() or len(key)>128:
        raise ValueError('Expected a short key')
    if entry.is_symlink():
        raise ValueError('Expected local source')
    entry = entry.resolve(strict=True)
    folder = (home or Path.home())/'.apl-notes'
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.is_symlink() or folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
        raise ValueError('Expected private notes directory')
    path = folder/'notes.sqlite'
    if path.is_symlink():
        raise ValueError('Unexpected notes link')
    db = sqlite3.connect(path)
    try:
        db.execute('CREATE TABLE IF NOT EXISTS notes(entry, key, query, digest, note, PRIMARY KEY(entry,key))')
        identity = (str(entry),key)
        if note is None:
            row = db.execute('SELECT query,digest,note FROM notes WHERE entry=? AND key=?',identity).fetchone()
            if not row:
                return dict(status='missing')
            query, expected, saved = row
        elif not note.strip() or len(note.encode())>512 or not query or not query.strip():
            raise ValueError('Expected query and 1–512 bytes of note text')
        # The canonical entry, full project revision, exact selected cards
        # and source locations must still agree. No note feeds the verifier.
        output = subprocess.check_output([compiler,'focus',entry,query],stderr=subprocess.PIPE)
        digest = hashlib.sha256(output).hexdigest()
        if note is None:
            if digest != expected:
                return dict(status='stale',query=query)
            return dict(status='current',query=query,untrusted_note=saved)
        if not json.loads(output)['cards']:
            raise ValueError('Query matched no functions')
        with db:
            db.execute('INSERT OR REPLACE INTO notes VALUES(?,?,?,?,?)',(*identity,query,digest,note))
        return dict(status='saved')
    finally:
        db.close()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('entry',type=Path)
    p.add_argument('key')
    p.add_argument('--compiler',type=Path,default=Path('build/aplc'))
    p.add_argument('--remember',nargs=2,metavar=('QUERY','NOTE'))
    args = p.parse_args()
    query,note = args.remember or (None,None)
    try:
        print(json.dumps(request(args.compiler,args.entry,args.key,query=query,note=note),separators=(',',':')))
    except (ValueError,OSError,sqlite3.Error,subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
