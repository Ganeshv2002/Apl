import json
import os
import subprocess as sp
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import impact

EXAMPLE = ROOT/'examples'/'impact'/'payroll.apl'


class Impact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = os.environ.get('APL_COMPILER') or str(ROOT/'build'/'aplc')
        if not Path(cls.compiler).exists():
            Path(cls.compiler).parent.mkdir(parents=True, exist_ok=True)
            sp.run(['rustc', '--edition=2021', '-O', ROOT/'compiler'/'aplc.rs', '-o', cls.compiler], check=True)

    def run_impact(self, patch, entry=EXAMPLE):
        return impact.impact(self.compiler, entry, patch)

    def test_behaviour_change_reaches_requirements_and_cases(self):
        report = self.run_impact(json.loads((EXAMPLE.parent/'raise-cap.json').read_text()))
        self.assertEqual(report['summary'], 'changes program output')
        self.assertEqual(report['changed'], ['cap'])
        self.assertEqual(report['not_affected'], ['bonus'])
        self.assertEqual(report['proof']['diagnostic']['violated'], 'ensures result <= 400')
        behaviour = report['behaviour']
        self.assertEqual(list(behaviour), ['cap', 'contribution', 'net', 'main'])
        for name, row in behaviour.items():
            self.assertEqual(row['status'], 'changed', name)
            self.assertNotEqual(row['old'], row['new'], name)
        self.assertGreater(behaviour['cap']['witness']['amount'], 400)
        self.assertEqual(behaviour['contribution']['new'] - behaviour['contribution']['old'], 100)
        statuses = {r['req']: r['status'] for r in report['requirements']}
        self.assertEqual(statuses, {'PAY-1042': 'violated', 'PAY-1100': 'behaviour-changed', 'PAY-1200': 'behaviour-changed'})
        failing = {(c['symbol'], c['expected'], c['new']) for c in report['cases_failing']}
        self.assertEqual(failing, {('contribution', 400, 500), ('main', 601600, 601500)})

    def test_refactor_is_proved_equivalent(self):
        report = self.run_impact(json.loads((EXAMPLE.parent/'refactor-cap.json').read_text()))
        self.assertEqual(report['summary'], 'no visible behaviour change (proved)')
        self.assertEqual(report['proof']['status'], 'proved')
        self.assertEqual({r['status'] for r in report['behaviour'].values()}, {'unchanged'})
        self.assertEqual({r['status'] for r in report['requirements']}, {'unchanged'})
        self.assertEqual(report['cases_failing'], [])

    def test_unrelated_branch_is_isolated(self):
        report = self.run_impact({'returns': {'bonus': 'level * 1000 + 0'}})
        self.assertEqual(list(report['behaviour']), ['bonus', 'main'])
        self.assertEqual(report['not_affected'], ['cap', 'contribution', 'net'])
        self.assertEqual(report['summary'], 'no visible behaviour change (proved)')
        changed = self.run_impact({'returns': {'bonus': 'level * 900'}})
        self.assertEqual(changed['behaviour']['bonus']['status'], 'changed')
        self.assertEqual(changed['requirements'], [dict(symbol='bonus', status='behaviour-changed',
                                                        intent='Bonus is 1000 cents per level', req='PAY-1300')])
        self.assertEqual([c['symbol'] for c in changed['cases_failing']], ['bonus', 'main'])

    def test_change_hidden_by_a_caller(self):
        # cap's new behaviour only differs above 400, which contribution can reach
        # but a caller restricted to small salaries cannot.
        src = EXAMPLE.read_text().replace('requires gross >= 0 && gross <= 100000000\n    return cap',
                                          'requires gross >= 0 && gross <= 8000\n    return cap')
        src = src.replace('return gross - contribution(gross)', 'return gross - contribution(min(gross, 8000))')
        with tempfile.TemporaryDirectory() as tmp:
            entry = Path(tmp)/'payroll.apl'
            entry.write_text(src)
            report = self.run_impact({'returns': {'cap': 'min(amount, 450)'}}, entry)
        self.assertEqual(report['behaviour']['cap']['status'], 'changed')
        for name in ('contribution', 'net', 'main'):
            self.assertEqual(report['behaviour'][name]['status'], 'unchanged', name)
        self.assertEqual(report['summary'], 'no visible behaviour change (proved)')

    def test_project_modules(self):
        entry = ROOT/'examples'/'workflow'/'modules'/'main.apl'
        report = self.run_impact({'returns': {'pay_clamp': 'max(n, 1)'}}, entry)
        clamp = report['behaviour']['pay_clamp']
        self.assertEqual((clamp['status'], clamp['old'], clamp['new']), ('changed', 0, 1))
        self.assertLessEqual(clamp['witness']['n'], 0)
        self.assertEqual(report['behaviour']['main']['status'], 'changed')
        self.assertEqual(report['requirements'][0]['req'], 'PAY-201')
        self.assertEqual(report['requirements'][0]['status'], 'violated')

    def test_signature_change_and_invalid_patches(self):
        whole = 'fn cap(value: Int) -> Int {\n    requires value >= 0\n    ensures result <= 400\n    return min(value, 400)\n}'
        report = self.run_impact({'functions': {'cap': whole}})
        self.assertEqual(report['behaviour']['cap']['status'], 'signature-changed')
        self.assertEqual(report['behaviour']['main']['status'], 'unchanged')
        for bad in [{'returns': {'cap': 'amount / 0'}}, {'returns': {'missing': '1'}}, {'unknown': {}}]:
            if 'unknown' in bad or 'missing' in bad['returns']:
                with self.assertRaises((ValueError, KeyError)):
                    self.run_impact(bad)
            else:
                self.assertEqual(self.run_impact(bad)['proof']['diagnostic']['code'], 'E017')

    def test_edited_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            edited = Path(tmp)/'payroll.apl'
            edited.write_text(EXAMPLE.read_text().replace('return min(amount, 400)', 'return if amount > 400 { 400 } else { amount }'))
            same = impact.impact(self.compiler, EXAMPLE, edited=edited)
            self.assertEqual(same['summary'], 'no visible behaviour change (proved)')
            edited.write_text(EXAMPLE.read_text().replace('return min(amount, 400)', 'return min(amount, 300)'))
            changed = impact.impact(self.compiler, EXAMPLE, edited=edited)
            self.assertEqual(changed['behaviour']['main']['status'], 'changed')
            out = sp.run([sys.executable, ROOT/'tools'/'impact.py', '--compiler', self.compiler, EXAMPLE, edited],
                         capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(out.stdout)['changed'], ['cap'])

    def test_contract_clauses_keep_keywords(self):
        card = json.loads(sp.check_output([self.compiler, 'deps', EXAMPLE, 'contribution']))
        self.assertEqual(card['contracts'], ['requires gross >= 0', 'requires gross <= 100000000'])

    def test_cli(self):
        out = sp.run([sys.executable, ROOT/'tools'/'impact.py', '--compiler', self.compiler, EXAMPLE,
                      EXAMPLE.parent/'refactor-cap.json'], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout)['summary'], 'no visible behaviour change (proved)')
        bad = sp.run([sys.executable, ROOT/'tools'/'impact.py', '--compiler', self.compiler, EXAMPLE, '/nonexistent.json'],
                     capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1)


if __name__ == '__main__':
    unittest.main()
