"""Compare layouts only on pinned, comment-free integer fixtures."""
import hashlib
import json
import re
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from run import FIX, CONTROLS, cases, tokens, variant
from grade_sessions import apply, REVIEWED
from sessions import load, prompt


def layout(src, mode):
    if mode == 'range':
        return src
    if '//' in src or '"' in src:
        raise ValueError('Only plain fixtures supported')
    lines = [' '.join(body.split()) for body in src.split('\nfn ')]
    text = '\nfn '.join(lines) + '\n'
    if mode == 'dense':
        text = re.sub(r' *([{}(),:=<>+*/-]) *', r'\1', text)
    return text


def main():
    trials = json.loads((FIX.parent / 'session-results.json').read_text())['trials']
    answers = {r['task']: r['answer'] for r in trials if r['arm'] == 'native'}
    guide = sp.check_output(['build/aplc', 'help', 'arithmetic'], text=True)
    totals = {}
    tasks = load()['pilot'][1:]
    with TemporaryDirectory(dir='build') as tmp:
        path, exe = Path(tmp)/'edit.apl', Path(tmp)/'edited'
        for mode in ('range', 'line', 'dense'):
            stats = dict(source=0, prompt=0, applied=[], missed=[], passed=0)
            for task in tasks:
                key = task['id']
                original = (FIX / (key+'.apl')).read_text()
                reviewed = apply(original, answers[key])
                digest = hashlib.sha256(reviewed.encode()).hexdigest()
                if reviewed != original.replace(*CONTROLS[key][0]) and (key,'native',digest) not in REVIEWED:
                    raise ValueError('Unreviewed edit')
                src = layout(variant(original, 'range'), mode)
                stats['source'] += tokens(src)
                header, payload = prompt(task, 'rust', None).split('\n', 1)
                fields = json.loads(payload)
                del fields['rust_edition_2021']
                fields.update(guide=guide, apl=src)
                stats['prompt'] += tokens(header+'\n'+json.dumps(fields, separators=(',', ':')))
                try:
                    edited = apply(src, answers[key])
                except ValueError:
                    stats['missed'].append(key)
                    continue
                if layout(edited, mode) != layout(variant(reviewed, 'range'), mode):
                    raise ValueError('Patch changed beyond formatting')
                stats['applied'].append(key)
                path.write_text(edited)
                sp.check_output(['build/aplc', 'build', path, '-o', exe])
                for args, expected in cases(key):
                    if sp.check_output([exe, *map(str, args)]) != f'{expected}\n'.encode():
                        raise ValueError('Output mismatch')
                    stats['passed'] += 1
            totals[mode] = stats
    print(json.dumps(totals, indent=2))


if __name__ == '__main__':
    main()
