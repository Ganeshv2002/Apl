import json
from pathlib import Path
import subprocess as sp
import tempfile
import unittest

from apl import native_driver


class NativeProofs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = native_driver()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'subject.apl'

    def query(self, action, src, *args, fail=False):
        self.path.write_text(src)
        result = sp.run([self.compiler,action,self.path,*args], capture_output=True,text=True)
        self.assertEqual(result.returncode, 1 if fail else 0, result)
        self.assertEqual(self.path.read_text(),src)
        return json.loads(result.stderr if fail else result.stdout)

    def test_spec_goals(self):
        src = Path('examples/impact/payroll.apl').read_text()
        card = self.query('spec',src,'contribution')['specs'][0]
        self.assertEqual(card['contracts'],['requires gross >= 0','requires gross <= 100000000'])
        self.assertNotIn('code',card)
        self.assertEqual(self.query('spec',src,'bogus',fail=True)['code'],'E031')
        goals = self.query('goals',src)['goals']
        self.assertTrue({'call','postcondition','assumption','divisor','range'} <= {g['kind'] for g in goals})
        self.assertEqual(len(goals),len({g['id'] for g in goals}))
        bad = self.query('goals',src.replace('amount, 400','amount, 500'),fail=True)
        self.assertEqual(bad['diagnostic']['code'],'E012')
        self.assertGreater(bad['diagnostic']['counterexample']['amount'],400)

    def test_contract_reasoning(self):
        src = '''fn cap(x: Int) -> Int {
        requires x >= 0 ensures result >= 0 ensures result <= 4 return min(x,4) }
        fn twice(x: Int) -> Int { requires x >= 0 ensures result <= 8 return cap(x) * 2 }
        fn main() -> Int { input y = 4 requires y >= 0 return twice(y) }'''
        self.assertIn('twice',self.query('modular',src)['by_contract'])
        weak = src.replace('ensures result <= 4','')
        self.assertIn('twice',self.query('modular',weak)['body_fallback'])
        for bad,code in [(src.replace('min(x,4)','x'),'E012'),
                         (src.replace('cap(x) *','cap(x - 1) *'),'E011'),
                         (src.replace('y >= 0','y >= 5'),'E011')]:
            self.assertEqual(self.query('modular',bad,fail=True)['code'],code)

    def test_branch_facts_cannot_escape(self):
        src = '''fn id(x: Int) -> Int { requires x > 0 ensures result == x return x }
        fn test(x: Int) -> Int { ensures result > 0 return if x > 0 { id(x) } else { 0 } }
        fn main() -> Int { return test(1) }'''
        self.assertEqual(self.query('modular',src,fail=True)['code'],'E012')

    def test_change_gates(self):
        src = Path('examples/impact/payroll.apl').read_text()
        changed = self.path.with_name('new.apl')
        changed.write_text(src.replace('min(amount, 400)','if amount > 400 { 400 } else { amount }'))
        self.assertEqual(self.query('equivalent',src,changed)['status'],'proved')
        changed.write_text(src.replace('min(amount, 400)','min(amount, 300)'))
        self.assertEqual(self.query('preserve',src,changed)['status'],'proved')
        self.assertIn('counterexample',self.query('equivalent',src,changed,fail=True))
        changed.write_text(src.replace('ensures result <= 400','ensures result <= 500'))
        self.assertEqual(self.query('preserve',src,changed,fail=True)['code'],'E037')
        src = 'fn cap() -> Int { return 4 } fn main() -> Int { ensures result <= cap() return 3 }'
        changed.write_text(src.replace('return 4','return 5'))
        self.assertEqual(self.query('preserve',src,changed,fail=True)['code'],'E012')
