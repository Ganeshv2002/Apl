import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]/'benchmarks/enterprise'
sys.path.insert(0,str(HERE))
from workloads import TASKS, SIZES, expected, expression, generate, inputs, update
from controls import FIXES
from summarize import summary
from live import Workspace
sys.path.pop(0)


class Workloads(unittest.TestCase):
    def test_scales_and_matched_rust_views(self):
        for c,size in enumerate(SIZES,1):
            state = TASKS[c-1][0]
            for apl in (True,False):
                files = generate(c,state,apl)
                self.assertEqual(sum(text.count('\n') for text in files.values()),size)
                self.assertEqual(len(files),3 if c==3 else 1)
            with tempfile.TemporaryDirectory() as folder:
                basic = Workspace(c,'rust',Path(folder))
                rich = Workspace(c,'enhanced',Path(folder))
                self.assertEqual(basic.files,rich.files)
                self.assertEqual(set(basic.context()),set(state)|{'main'})
                self.assertEqual(set(rich.context()),set(state)|{'main'})
                self.assertEqual(basic.context('tariff0')['tariff0']['file'],'main.rs')

    def test_isolated_grammar(self):
        for bad in ('x; exit()', 'unsafe()', 'x.__class__', 'x ** 2','1//2',
                    'x + unknown', 'min(x)', 'x\n}', 'x % 10','x / (lambda: 1)()'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                expression(bad,[])
        self.assertEqual(expression('max(x - 1, 0)',[]),'max((x - 1), 0)')
        for i,patch in enumerate(FIXES,1):
            self.assertNotEqual(update(i,0,TASKS[i-1][0],patch),TASKS[i-1][0])
        with self.assertRaises(ValueError):
            update(4,0,TASKS[3][0],{'common':'min(x / 8,800)'})
        with self.assertRaises(ValueError):
            update(5,0,TASKS[4][0],{'city':'0'})
        with self.assertRaises(ValueError):
            update(7,1,TASKS[6][0],{'plan0':'500'})

    def test_oracles(self):
        self.assertEqual(expected(2,199),186)
        self.assertEqual(expected(3,5250),267)
        self.assertEqual(expected(5,749),0)
        self.assertEqual(expected(6,21000),20575)
        self.assertEqual(expected(7,1000000,19),sum(200+17*i for i in range(15,20)))
        for i in range(1,8):
            self.assertEqual(len(inputs(i,0)),64)
        with self.assertRaises(ValueError):
            summary([])

    def test_measured_runs(self):
        rows = list(map(json.loads,(HERE/'results/trials.jsonl').read_text().splitlines()))
        self.assertEqual(summary(rows),json.loads((HERE/'results/summary.json').read_text()))
        for invalid in [rows[:-1],rows+[rows[0]],rows[1:]+[dict(rows[0],turns=[])]]:
            with self.assertRaises(ValueError):
                summary(invalid)
        rows[0]['turns'][0]['usage']['inputTokens'] = 0
        with self.assertRaises(ValueError):
            summary(rows)
