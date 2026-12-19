import tempfile
import unittest
from pathlib import Path
from apl_context import locate


class Discovery(unittest.TestCase):
    def test_links(self):
        for query,key in [('worker deduction','payroll.contribution'),('adjacent bounds','compiler.bounds'),
                          ('parallel batches','benchmark.batch'),('rename','agent.rename'),
                          ('native concurrency','runtime.concurrency'),
                          ('compile time verification','compiler.verification'),
                          ('locate business rule','agent.context'),
                          ('incremental proof cache','compiler.incremental'),
                          ('typed intermediate representation','compiler.ir'),
                          ('dependency retrieval','compiler.impact'),
                          ('automatic invariants','compiler.invariants')]:
            card=locate('.',query)['items'][0]
            self.assertEqual(card['id'],key)
            self.assertFalse(card['unresolved'])
            for field in ('business','architecture','intent','functionality','code'):
                self.assertTrue(card[field])

    def test_inline_and_drift(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'tax.apl'
            path.write_text('// business tax credit\n// intent rebate\nfn main() -> Int { return 1 }')
            first=locate(d,'rebate')
            self.assertEqual(first,locate(d,'rebate'))
            self.assertEqual(first['items'][0]['code'][0][1],3)
            path.write_text('\n'+path.read_text())
            self.assertNotEqual(first['revision'],locate(d,'rebate')['revision'])
            (Path(d)/'apl.context.json').write_text('{"test":{"anchors":{"tax.apl":["gone"]}}}')
            self.assertTrue(locate(d,'test')['items'][0]['unresolved'])

    def test_incomplete_edit(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'bad.apl').write_text('context {')
            (Path(d)/'good.apl').write_text('fn main() -> Int { return 1 }')
            self.assertEqual(locate(d,'good')['items'][0]['id'],'good.apl')
            self.assertTrue(locate(d,'bad')['items'][0]['unresolved'])

    def test_limits(self):
        self.assertFalse(locate('.','randomxyz')['items'])
        with self.assertRaises(ValueError):
            locate('.','contribution',budget=512)
        self.assertEqual(locate('.','payroll')['next'],1)
