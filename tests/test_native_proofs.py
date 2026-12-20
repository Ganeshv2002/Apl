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

    def test_mutation_gate(self):
        source = Path('examples/invoice.apl').read_text()
        result = self.query('mutation-gate',source,'due')
        self.assertTrue(result['gate'])
        self.assertEqual((result['score'],result['equivalent']),(1,1))
        self.assertTrue({'condition','operator','boundary'} <=
                        {p['family'] for p in result['reports'][0]['probes']})
        weak = Path('examples/functions.apl').read_text()
        report = self.query('mutation-gate',weak,'savings',fail=True)
        self.assertFalse(report['gate'])
        zero = report['reports'][0]['probes'][0]
        self.assertEqual(zero['status'],'survived')
        self.assertGreaterEqual(zero['witness']['pay'],20)
        self.assertTrue(self.query('audit',weak,'savings')['actionable'])

    def test_mutation_checks_transitive_callers_and_safety(self):
        src = ('fn a() -> Int { return 2 } fn b() -> Int { return a() } '
               'fn main() -> Int { ensures result == 2 return b() }')
        info = self.query('mutate',src,'a')
        self.assertTrue(info['gate'])
        self.assertEqual(info['reports'][0]['probes'][0]['diagnostic']['symbol'],'main')
        self.assertEqual(self.query('mutate',src.replace('== 2','== 3'),fail=True)['code'],'E012')
        info = self.query('mutate','fn main() -> Int { return 2 * 0 }')
        self.assertIn('E007',[p.get('code') for p in info['reports'][0]['probes']])

    def test_mutation_limits(self):
        src = 'fn main() -> Int { ensures result == 0 return ' + '+'.join(['0']*35) + ' }'
        info = self.query('mutation-gate',src,fail=True)
        self.assertTrue(info['reports'][0]['truncated'])
        self.assertEqual(info['reports'][0]['verdict'],'inconclusive')
        source = 'domain Money fn f(x: Int) -> Money { return Money(1) } fn main() -> Int { return Int(f(2)) }'
        info = self.query('mutation-gate',source,'f',fail=True)
        self.assertEqual(info['unknown'],0)
        self.assertIn('Money(x)',[p['alternative'] for p in info['reports'][0]['probes']
                                  if p['status']=='survived'])
        # Swapping scalar * domain for scalar / domain remains unsupported.
        unsupported = source.replace('return Money(1)','return 2 * Money(1)')
        info = self.query('mutation-gate',unsupported,'f',fail=True)
        self.assertGreater(info['unknown'],0)

    def test_typed_mutations(self):
        src = Path('examples/domains/contribution.apl').read_text()
        result = self.query('mutation-gate',src,'contribution')
        self.assertEqual((result['rejected'],result['unknown']),(8,0))
        converted = next(p for p in result['reports'][0]['probes'] if p['family']=='conversion')
        self.assertEqual(converted['alternative'],'Cents(Int(rate))')
        self.assertEqual(converted['code'],'E012')
        main = self.query('mutation-gate',src,'main',fail=True)
        self.assertEqual((main['survived'],main['unknown']),(4,0))
        enum = self.query('mutate',Path('examples/workflow/status.apl').read_text())
        self.assertEqual(enum['unknown'],0)
        self.assertGreater(enum['survived'],0)
        self.assertTrue(any(p['family']=='variant' for p in enum['reports'][0]['probes']))
        mixed = 'domain Unit fn main() -> Int { let n = Unit(4) return 1 }'
        result = self.query('mutate',mixed)
        self.assertIn('Int(n)',[p['alternative'] for p in result['reports'][0]['probes']])

    def test_domain_invariant(self):
        src = Path('examples/domains/contribution.apl').read_text()
        self.assertEqual(self.query('bounds',src,'BasisPoints','0','10000')['sites'],4)
        failure = self.query('bounds',src,'Cents','0','100000000',fail=True)
        pair = failure['counterexample']
        self.assertGreater(pair['pay'] * pair['rate'],100000000)
        self.assertEqual(self.query('bounds',src,'Int','0','10',fail=True)['code'],'E039')
        src = 'domain Rate fn main() -> Rate { input n = 0 return if n == 1 { Rate(n) } else { Rate(0) } }'
        self.assertEqual(self.query('bounds',src,'Rate','0','1')['sites'],2)
        src = 'domain Rate fn f(n: Rate) -> Rate { return n } fn main() -> Rate { return f(Rate(0)) }'
        self.assertEqual(self.query('bounds',src,'Rate','0','100',fail=True)['symbol'],'f')

    def test_replay(self):
        import os
        src = Path('examples/batch.apl').read_text()
        sessions = self.query('smt',src)['sessions']
        self.assertTrue(any('summary' in s['smt2'] for s in sessions))
        for session in sessions:
            self.assertNotIn(':timeout',session['smt2'])
            self.assertEqual(session['smt2'].count('(check-sat)'),len(session['expected']))
        result = sp.run([self.compiler,'double-check',self.path],capture_output=True,
                        env={**os.environ,'PATH':''})
        self.assertEqual(result.returncode,1)
        self.assertEqual(json.loads(result.stderr)['code'],'E038')
        self.assertEqual(self.query('double-check','fn main() -> Int { return 0 }',fail=True)['code'],'E038')
        bad = 'fn main() -> Int { ensures result == 1 return 0 }'
        self.assertEqual(self.query('double-check',bad,fail=True)['code'],'E012')

    def test_independent_examples(self):
        src = Path('examples/functions.apl').read_text()
        cases = 'examples/verification/savings.cases'
        self.assertEqual(self.query('test',src,'savings',cases)['cases'],4)
        report = self.query('mutation-gate',src,'savings',cases)
        self.assertEqual((report['killed_by_test'],report['survived']),(5,0))
        self.assertEqual(report['reports'][0]['probes'][0]['case_line'],3)
        report = self.query('test-binary',src,'examples/verification/payroll.cases')
        self.assertEqual((report['binary'],report['cases']),(True,6))

    def test_bad_examples_never_count_as_mutant_kills(self):
        src = Path('examples/functions.apl').read_text()
        path = self.path.with_suffix('.cases')
        for bad in ('','1 => 2','-1 => 0','0 1 => 0','0 => z','0 => 0\n'*257):
            path.write_text(bad)
            self.assertEqual(self.query('mutation-gate',src,'savings',path,fail=True)['code'],'E040')
        path.write_text('0 => 0')
        self.assertFalse(self.query('mutation-gate',src,'savings',path,fail=True)['gate'])
        path.write_text('# signed division\n-7 3 => -2\n7 -3 => -2\n')
        src = ('fn divide(a: Int,b: Int) -> Int { requires b != 0 requires a >= 0 - 10 '
               'return a / b } fn main() -> Int { return divide(9,3) }')
        self.assertEqual(self.query('test',src,'divide',path)['cases'],2)

    def test_mutation_summary_keeps_decisions(self):
        for file, args in [('invoice',['due']),('domains/contribution',[]),
                           ('functions',['savings','examples/verification/savings.cases']),
                           ('functions',['savings'])]:
            source = Path('examples/'+file+'.apl').read_text()
            full = self.query('mutate',source,*args)
            brief = self.query('mutation-summary',source,*args)
            details = full.pop('reports')
            reports = brief.pop('reports')
            self.assertEqual(brief,full)
            self.assertEqual(len(details),len(reports))
            for detail, report in zip(details,reports):
                for field in ('symbol','verdict','truncated'):
                    self.assertEqual(report[field],detail[field])
                for status in ('unknown','survived'):
                    probes = [p for p in detail['probes'] if p['status']==status]
                    self.assertEqual(report[status],len(probes))
                    self.assertEqual([p for p in report['examples'] if p['status']==status],
                                     probes[:1])
        truncated = 'fn main() -> Int { ensures result == 0 return ' + '+'.join(['0']*35) + ' }'
        brief = self.query('mutation-summary',truncated)
        self.assertFalse(brief['gate'])
        self.assertTrue(brief['reports'][0]['truncated'])

    def test_result_gap_outside_mutations(self):
        src = Path('examples/verification/ambiguous.apl').read_text()
        self.assertTrue(self.query('mutation-gate',src,'fee')['gate'])
        report = self.query('unique',src,'fee',fail=True)
        self.assertEqual(report,dict(status='ambiguous',code='E042',symbol='fee',
                                    inputs={},actual=41,alternative=43))
        fixed = src.replace('result <= 43','result <= 41')
        self.assertEqual(self.query('unique',fixed,'fee')['status'],'unique')
        self.assertEqual(self.query('unique',src.replace('return 41','return 42'),'fee',
                                    fail=True)['code'],'E012')

    def test_result_uniqueness_at_shared_inputs(self):
        src = Path('examples/functions.apl').read_text()
        gap = self.query('unique',src,'savings',fail=True)
        self.assertEqual(gap['actual'],gap['inputs']['pay']//20)
        self.assertGreaterEqual(gap['alternative'],0)
        self.assertNotEqual(gap['actual'],gap['alternative'])
        for file,name in [('invoice','due'),('batch','main'),('domains/contribution','contribution')]:
            source = Path('examples/'+file+'.apl').read_text()
            self.assertEqual(self.query('unique',source,name)['status'],'unique')
        exact = 'fn main() -> Int { input x = 1 let y = min(x,9) ensures result >= y ensures result <= y return y }'
        self.assertEqual(self.query('unique',exact,'main')['status'],'unique')
        self.assertEqual(self.query('unique',exact,'missing',fail=True)['code'],'E031')

    def test_unique_restricts_tags_and_replays_candidates(self):
        src = Path('examples/workflow/status.apl').read_text()
        gap = self.query('unique',src,'eligibility',fail=True)
        self.assertIn(gap['alternative'],range(3))
        self.assertNotEqual(gap['actual'],gap['alternative'])
        src = 'fn main() -> Int { ensures result >= 0 ensures result <= 1 ensures 1 / result == 1 return 1 }'
        # A solver may consider the totalized 1/0 satisfiable. Invalid
        # candidates must never appear as real ambiguities.
        self.path.write_text(src)
        result = sp.run([self.compiler,'unique',self.path,'main'],capture_output=True,text=True)
        if result.returncode:
            self.assertEqual(json.loads(result.stderr)['code'],'E018')
        else:
            self.assertEqual(json.loads(result.stdout)['status'],'unique')
