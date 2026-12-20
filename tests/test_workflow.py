import json
import tempfile
import unittest
from pathlib import Path

from apl import native_driver
from tools import workflow as w
from tools.agent import patched, call

CAP = Path('examples/workflow/cap.apl')


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = native_driver()

    def test_context(self):
        self.assertEqual(w.find(self.compiler, CAP, 'PAY-1042')['matches'][0]['symbol'], 'cap')
        self.assertFalse(w.find(self.compiler, CAP, 'PAY-104')['matches'])
        card = w.context(self.compiler, CAP.read_bytes(), 'cap', 4, 300)
        self.assertLessEqual(len(w.wire(card).encode()) + 1, 300)
        self.assertIn('code', card['omitted'])
        with self.assertRaises(ValueError):
            w.context(self.compiler, CAP.read_bytes(), 'cap', 4, 10)

    def test_guard_and_edits(self):
        for patch in [{'functions': {'cap': 'fn cap(a: Int) -> Int { return a } fn extra() -> Int { return 1 }'}},
                      {'requires': {'cap': ['amount >= 0 requires amount == 500']}}]:
            with self.assertRaises(ValueError):
                patched(self.compiler, CAP.read_bytes(), patch)
        with self.assertRaisesRegex(ValueError, 'E009'):
            call(self.compiler, 'ir', b'fn main() -> Int { return '+b'div_or('*24+b'1'+b',1,0)'*24+b' }')

    def test_gate(self):
        self.assertEqual(w.check(self.compiler, CAP.read_bytes())['native'], 'built')
        with self.assertRaisesRegex(ValueError, 'E012'):
            w.check(self.compiler, CAP.read_bytes().replace(b'return min(amount, 400)', b'return 0'))

    def test_totals(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'study'
            row = dict(arm='apl', trial='a', accepted=False, input=100, output=10)
            path.write_text(json.dumps(row))
            self.assertIsNone(w.tokens(path)['apl']['tokens_per_accepted'])
            path.write_text(path.read_text()+'\n'+json.dumps(dict(row, trial='b', accepted=True)))
            self.assertEqual(w.tokens(path)['apl']['tokens_per_accepted'], 220)
            path.write_text(path.read_text()+'\n'+json.dumps(row))
            with self.assertRaises(ValueError):
                w.tokens(path)

    def test_effect_limit(self):
        src = b"""fn pair(n: Int) -> Int {
            concurrent { let a = n let b = n }
            return a
        }
        fn wrap(n: Int) -> Int effects {} { return pair(n) }
        fn main() -> Int { return wrap(1) }"""
        with self.assertRaisesRegex(ValueError, 'E035'):
            call(self.compiler, 'ir', src)
        fixed = src.replace(b'effects {}', b'effects {scoped_threads}')
        self.assertIn('scoped_threads', call(self.compiler, 'deps', fixed, 'main')['effects'])

    def test_modules_and_examples(self):
        entry = CAP.parent/'modules/main.apl'
        source, index = w.project.load(self.compiler, entry)
        self.assertEqual(index['pay_clamp']['line'], 2)
        cases = [json.loads(line) for line in w.project.case_path(entry).read_text().splitlines()]
        self.assertEqual(w.check(self.compiler, source, cases)['tests'], 2)
        cases[0]['expected'] = 1
        with self.assertRaisesRegex(ValueError, 'Case 1'):
            w.check(self.compiler, source, cases)
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/'x.apl'
            file.write_text('import x\nfn main() -> Int { return 0 }')
            file.with_suffix('.aplm').write_text('import x\n')
            with self.assertRaisesRegex(ValueError, 'cycle'):
                w.project.load(self.compiler, file)
            file.with_suffix('.aplm').write_text('fn other() -> Int { return 0 }')
            with self.assertRaisesRegex(ValueError, 'prefix'):
                w.project.load(self.compiler, file)

    def test_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/'x.apl'
            with self.assertRaises(ValueError) as caught:
                call(self.compiler, 'check', CAP.read_bytes().replace(b'return min(amount, 400)', b'return 0'))
            for _ in range(2):
                w.project.capture(file, json.loads(str(caught.exception)))
            case = json.loads(w.project.case_path(file).read_text())
            self.assertEqual(case['symbol'], 'cap')
            self.assertEqual(w.check(self.compiler, CAP.read_bytes(), [case])['tests'], 1)
