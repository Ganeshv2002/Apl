"""Regression cases observed in the main-branch review."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from apl import native_driver
from tools import impact


class Changes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = native_driver()

    def compare(self, old, new):
        with tempfile.TemporaryDirectory() as tmp:
            p, q = [Path(tmp)/f'{name}.apl' for name in ('before','after')]
            p.write_text(old)
            q.write_text(new)
            full = impact.impact(self.compiler, p, edited=q)
            brief = json.loads(subprocess.check_output([self.compiler,'impact',p,q,'--brief']))
            self.assertEqual(brief.pop('not_affected_count'),len(full['not_affected']))
            for k,v in brief.items():
                self.assertEqual(full[k],v)
            self.assertEqual((p.read_text(),q.read_text()),(old,new))
            return full

    def test_defaults_and_constants(self):
        for src in ('fn main() -> Int { input n = 1 return n }','fn main() -> Int { return 1 }'):
            report = self.compare(src,src.replace('1','2'))
            self.assertTrue(report['default_output_changes'])
            change = report['behaviour']['main']
            self.assertEqual((change['status'],change['old'],change['new']),('changed',1,2))
        src = 'fn main() -> Int { input n = 1 return min(n, 0) }'
        self.assertFalse(self.compare(src,src.replace('1','2'))['default_output_changes'])

    def test_domain_changes_both_directions(self):
        before = 'fn main() -> Int { input x = 2 requires x >= 0 return x }'
        after = before.replace('>= 0','>= 1')
        for old,new,direction in ((before,after,'removed'),(after,before,'added')):
            report = self.compare(old,new)
            self.assertEqual(report['summary'],'changes accepted inputs')
            self.assertEqual(report['behaviour']['main'],
                             dict(status='domain-changed',direction=direction,witness={'x':0}))

    def test_caller_masking_and_typed_helper(self):
        src = ('domain Money fn f(x: Money) -> Money { requires x >= Money(0) return x } '
               'fn main() -> Money { input n = 2 requires n >= 1 return f(Money(n)) }')
        change = self.compare(src,src.replace('Money(0)','Money(1)'))['behaviour']
        self.assertEqual(change['f']['status'],'domain-changed')
        self.assertEqual(change['main']['status'],'unchanged')
        same = self.compare(src,src.replace('return x','return x + Money(0)'))
        self.assertEqual(same['behaviour']['f'],dict(status='unchanged'))

    def test_record_and_broken_contract(self):
        src = Path('examples/invoice.apl').read_text()
        same = self.compare(src,src.replace('bill.credit >= bill.subtotal','bill.credit > bill.subtotal'))
        self.assertEqual(same['behaviour']['due']['status'],'unchanged')
        broken = self.compare(src,src.replace('bill.subtotal - bill.credit }','bill.subtotal }'))
        self.assertEqual(broken['proof']['diagnostic']['code'],'E012')
        self.assertEqual(broken['behaviour']['due']['status'],'changed')

    def test_stale_patch(self):
        with self.assertRaisesRegex(ValueError,'Stale'):
            impact.impact(self.compiler,Path('examples/functions.apl'),
                          dict(revision='stale',returns={'main':'1'}))
