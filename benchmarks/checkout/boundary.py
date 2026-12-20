"""Check the same one-character fault in every implementation."""
import json
import subprocess as sp
import tempfile
from pathlib import Path

from run import APLC, HERE, LANGS, ROOT, expected, prepare, verify


def demonstrate(tmp):
    original = HERE / 'checkout.apl'
    report = json.loads(sp.check_output([APLC, 'mutate', original, 'main']))
    probe, = [p for p in report['reports'][0]['probes'] if p['family'] == 'condition']
    if probe['status'] != 'survived' or 'net > 5000' not in probe['alternative']:
        raise ValueError(probe)
    witness = probe['witness']
    if expected(witness['subtotal'], witness['member'], True) != 5000:
        raise ValueError(witness)
    args = (5000, 0)
    outputs = {}
    for lang in LANGS:
        text = (HERE / f'checkout.{lang}').read_text()
        if text.count('net >= 5000') != 1:
            raise ValueError(lang)
        path = tmp / f'checkout.{lang}'
        cmd = prepare(lang, path, text.replace('net >= 5000', 'net > 5000'))
        verify(cmd, args, 5499)
        outputs[lang] = 5499
    return dict(apl_probe=probe, inputs=args, expected=expected(*args, True), faulty_outputs=outputs)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as folder:
        print(json.dumps(demonstrate(Path(folder)), indent=2))
