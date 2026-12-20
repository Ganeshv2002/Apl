"""Local, read-only tour of three compiler checks. No network or model calls."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apl import native_driver


def tour():
    compiler = native_driver()

    def run(*args, code=0):
        process = subprocess.run([compiler, *args], text=True, capture_output=True)
        if process.returncode != code:
            raise RuntimeError(process.stderr or process.stdout)
        return json.loads(process.stderr if code else process.stdout)

    fee = ROOT/'examples/verification/ambiguous.apl'
    print('1. A fee must be between 41 and 43, excluding 42.')
    result = run('mutation-gate', fee, 'fee')
    if not result['gate'] or result['rejected'] != 4:
        raise RuntimeError(result)
    print('   All four generated mutations were rejected. Is the fee fully specified?')
    gap = run('unique', fee, 'fee', code=1)
    if (gap['code'], gap['actual'], gap['alternative']) != ('E042', 41, 43):
        raise RuntimeError(gap)
    print('2. Both 41 and 43 satisfy the contract. A policy decision is missing.')
    print('   For this demonstration the policy owner chooses 41.')
    with tempfile.TemporaryDirectory() as tmp:
        revised = Path(tmp)/'fee.apl'
        revised.write_text(fee.read_text().replace('ensures result <= 43', 'ensures result <= 41'))
        fixed = run('unique', revised, 'fee')
        review = run('impact', fee, revised, '--brief')
        if (fixed['status'] != 'unique' or review['proof']['status'] != 'proved' or
                review['behaviour']['main']['status'] != 'unchanged'):
            raise RuntimeError((fixed,review))
    print('3. The revised contract admits only 41. The program still returns the same fee.')
    print('   Try your own rule in examples/verification/ambiguous.apl.')


if __name__ == '__main__':
    tour()
