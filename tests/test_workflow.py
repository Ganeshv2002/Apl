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
