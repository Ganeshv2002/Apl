import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from tools.pilot import ROOT, grade_edit, load, schedule


class Pilot(unittest.TestCase):
    def test_pinned_inputs(self):
        spec = load()
        self.assertEqual([x['id'] for x in spec['service_specs']], [f'T{i:02}' for i in range(1,13)])
        for file in ['manifest.json', 'fixtures/P02.apl','fixtures/P05.rs']:
            with self.subTest(file=file), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)/'pilot'
                shutil.copytree(ROOT,root)
                (root/file).write_text('altered')
                with self.assertRaises(ValueError):
                    load(root)

    def test_schedule(self):
        jobs = list(schedule(load()))
        self.assertEqual(jobs,list(schedule(load())))
        self.assertEqual(len(jobs),108)
        self.assertEqual(len({j['run'] for j in jobs}),108)
        self.assertEqual(sum(bool(j['editable']) for j in jobs),90)
        counts = Counter((j['task'],j['arm'],j['position']) for j in jobs)
        self.assertEqual(len(counts),54)
        self.assertEqual(set(counts.values()),{2})
        for job in jobs:
            self.assertEqual(job['editable'],[] if job['task']=='P01' else [job['source']])
            self.assertTrue((ROOT/job['source']).is_file())

    def test_mutants(self):
        spec = load()
        job = next(j for j in schedule(spec) if j['task']=='P02')
        checks = dict(fresh_build=True,contract_intact=True,tests_complete=True,structure_intact=True)
        expected = [output for _,output in spec['pilot'][1]['examples']]
        limits = spec['limits']
        def grade(values, files=job['editable'], usage=limits, **flags):
            return grade_edit(job,files,checks|flags,expected,values,usage,limits)
        self.assertEqual(grade(expected),'accepted')
        for bad in ([75,0,28],[0,0,0],[60]*3,[],expected[:-1],[60,False,28]):
            self.assertNotEqual(grade(bad),'accepted')
        for key in checks:
            self.assertEqual(grade(expected,**{key:False}),'validation')
        for key in limits:
            self.assertEqual(grade(expected,usage=limits|{key:limits[key]+1}),'budget')
        self.assertEqual(grade(expected,files=job['editable']+['tests.py']),'scope')
