"""Export A05 language sources from the original Git tree, never from main."""
import argparse
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
COMMIT = '76d658a9c66cb3892cf91992209e91b992c88f0e'
TREE = '3f26945237837c85d19e16e608fd3ee50c6d1f80'
FILES = ('compiler/aplc.rs', 'compiler/proof.rs', 'compiler/inputs.rs.txt',
         'apl.py', 'apl_verify.py', 'apl_context.py', 'apl.context.json',
         'docs/usage.md', 'README.md')


def git(*args):
    return subprocess.check_output(['git', '--no-replace-objects', *args], cwd=ROOT)


def export(destination, revision=COMMIT):
    tree = git('rev-parse', '--verify', '--end-of-options', revision+'^{tree}').decode().strip()
    if tree != TREE:
        raise ValueError('Unexpected A05 tree. Fetch the pinned revision.')
    destination.mkdir(parents=True, exist_ok=False)
    for name in FILES:
        path = destination/name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(git('show', TREE+':'+name))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--revision',default=COMMIT,help='Only identical Git trees qualify')
    args = parser.parse_args()
    export(args.destination,args.revision)
    print(TREE)
