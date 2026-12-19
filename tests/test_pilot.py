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

    def test_ledger_replay(self):
        from tools.pilot_ledger import replay
        spec = load()
        jobs = list(schedule(spec))
        events = []
        for job in jobs:
            run = job['run']
            events.append(dict(run=run,seq=0,input_tokens=10,output_tokens=3,
                               calls=1,repairs=0,repeated_reads=0))
            failed = '-r2-' in run
            if failed:
                events.append(dict(events[-1],seq=1,repairs=1))
            events.append(dict(run=run,seq=2 if failed else 1,agent='model'+str(job['family']),
                               outcome='timeout' if failed else 'accepted',friction='none',elapsed_ms=25))
        def grade(rows):
            return replay(rows,jobs,spec['limits'])
        result = grade(events)
        self.assertEqual(result,grade(reversed(events)))
        self.assertEqual(len(result['edits']),6)
        for row in result['edits']:
            self.assertEqual((row['runs'],row['accepted'],row['tokens'],row['tokens_per_accept']),
                             (15,10,260,26))
        for bad in [events[:-1],events+[events[0]],events[1:],
                    [dict(events[0],calls=41),*events[1:]]]:
            with self.assertRaises(ValueError):
                grade(bad)
        missing = [dict(e,input_tokens=None) if 'input_tokens' in e else e for e in events]
        self.assertTrue(all(row['tokens_per_accept'] is None for row in grade(missing)['edits']))

    def test_frozen_language_revision(self):
        from tools.pilot_baseline import COMMIT, export
        self.assertEqual(load()['baseline'], COMMIT)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                export(Path(tmp)/'unexpected','HEAD')

    def test_trial_export(self):
        from tools.trial import export
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'trial'
            export('P02','apl',dest)
            self.assertEqual(sorted(p.name for p in dest.iterdir()),['P02.apl','task.json'])
            with self.assertRaises(FileExistsError):
                export('P02','rust',dest)
            with self.assertRaises(ValueError):
                export('../etc','apl',dest)
