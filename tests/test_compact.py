import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from apl import Error, Parser, native_driver, run


class CompactContracts(unittest.TestCase):
    source = ('fn main() -> Int { input x = 1 requires 0 <= x < 10 && x != 5 '
              'ensures 0 <= result < 10 return x }')

    def test_interpreter_boundaries(self):
        program = Parser(self.source).program()
        for x in (-1, 0, 1, 5, 9, 10):
            with self.subTest(x=x):
                if x in (0, 1, 9):
                    self.assertEqual(run(program, values=[x]), x)
                else:
                    with self.assertRaises(Error) as caught:
                        run(program, values=[x])
                    self.assertEqual(caught.exception.info['code'], 'E011')

    def test_proof_and_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'bounds.apl'
            path.write_text(self.source)
            compiler = native_driver()
            report = json.loads(subprocess.check_output([compiler, 'deps', path, 'main']))
            self.assertEqual(report['contracts'], ['requires 0 <= x', 'requires x < 10',
                'requires x != 5', 'ensures 0 <= result', 'ensures result < 10'])
            subprocess.check_output([compiler, 'check', path])
            for clause, failed, witness in [('0 < result < 10', '0 < result', 0),
                                            ('0 <= result < 9', 'result < 9', 9)]:
                path.write_text(self.source.replace('0 <= result < 10', clause))
                p = subprocess.run([compiler, 'check', path], capture_output=True)
                self.assertEqual(p.returncode, 1)
                error = json.loads(p.stderr)
                self.assertEqual(error['code'], 'E012')
                self.assertEqual(error['violated'], 'ensures '+failed)
                self.assertEqual(error['counterexample'], {'x': witness})

    def test_reject_invalid_chains(self):
        for clause in ('0 <= x > 2', '0 == x < 10', '0 < x + 1 < 10',
                       '0 < x < 10 < 12', '0 <= x <=', '0 < x < 10 || x == 20'):
            with self.subTest(clause=clause), self.assertRaises(Error):
                Parser(self.source.replace('0 <= x < 10', clause)).program()


class Bundles(unittest.TestCase):
    def test_exact_reconstruction_and_budget(self):
        for path, names, key in [
            ('examples/functions.apl', ['main', 'savings'], 'revision'),
            ('examples/workflow/modules/main.apl', ['pay_clamp', 'main'], 'project_revision')
        ]:
            cmd = [native_driver(), 'bundle', path, ','.join(names)]
            raw = subprocess.check_output(cmd)
            obj = json.loads(raw)
            self.assertEqual(raw, subprocess.check_output(cmd+[str(len(raw))]))
            self.assertEqual(len(obj['functions']), len(names))
            for name, card in zip(names, obj['functions']):
                self.assertNotIn(key, card)
                original = subprocess.check_output([native_driver(), 'card', path, name, 'impl'])
                self.assertEqual({key: obj[key], **card}, json.loads(original))
            for args in [cmd+[str(len(raw)-1)], cmd[:-1]+['main,missing'],
                         cmd[:-1]+['main,main'], cmd[:-1]+['main,']]:
                p = subprocess.run(args, capture_output=True)
                self.assertEqual(p.returncode, 1)
                self.assertFalse(p.stdout)
                self.assertIn('code', json.loads(p.stderr))

    def test_session_same_length_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'input.apl'
            with subprocess.Popen([native_driver(), 'session', path], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True) as proc:
                try:
                    revisions = set()
                    for n in (1, 2):
                        path.write_text(f'fn main() -> Int {{ return {n} }}')
                        print('bundle main', file=proc.stdin, flush=True)
                        reply = json.loads(proc.stdout.readline())
                        self.assertIn(f'return {n}', reply['functions'][0]['code'])
                        revisions.add(reply['revision'])
                    self.assertEqual(len(revisions), 2)
                finally:
                    print('quit', file=proc.stdin, flush=True)

    def test_arithmetic_help(self):
        guide = subprocess.check_output([native_driver(), 'help', 'arithmetic'], text=True)
        self.assertIn('0 <= x < n', guide)
        self.assertIn('I64_MIN', guide)
        self.assertLess(len(guide.split()), 125)
