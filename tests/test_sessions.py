"""Offline controls only. No model requests or arbitrary worker execution."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'benchmarks/agent'))
import grade_sessions as grade
import sessions
sys.path.pop(0)


class Sessions(unittest.TestCase):
    def test_accounting(self):
        rows = [dict(task=task, arm=arm, model=sessions.MODEL, accepted=task != 'P03',
                     usage=dict(input_tokens=10, cached_input_tokens=7, output_tokens=2),
                     setup_ms=1, agent_ms=5, grade_ms=2)
                for task in grade.CONTROLS for arm in sessions.ARMS]
        report = grade.summarize(rows)
        self.assertEqual(report['native']['tokens_per_accepted'], 15)
        self.assertEqual(report['native']['ms_per_accepted'], 10)
        for bad in (rows[:-1], rows+[rows[0]], [dict(rows[0], model='other')]+rows[1:]):
            with self.assertRaises(ValueError):
                grade.summarize(bad)
        for row in rows:
            row['accepted'] = False
        self.assertIsNone(grade.summarize(rows)['rust']['tokens_per_accepted'])
        rows[0]['usage']['input_tokens'] = None
        with self.assertRaises(ValueError):
            grade.summarize(rows)

    def test_capture(self):
        message = json.dumps(dict(type='item.completed', item=dict(type='agent_message', text='[]')))
        usage = json.dumps(dict(type='turn.completed', usage=dict(input_tokens=5, output_tokens=1)))
        self.assertEqual(sessions.decode(message+'\n'+usage)[1], '[]')
        for data in (message, usage, '\n'.join([message, usage, usage]),
                     message.replace('agent_message', 'command_execution')+'\n'+usage):
            with self.assertRaises(ValueError):
                sessions.decode(data)

    def test_fail_closed(self):
        with self.assertRaisesRegex(ValueError, 'Unreviewed'):
            grade.grade('P05', 'rust', 'fn solve() {}', Path('.'))
        for patch in ('[]', '[["","x"]]', '[["missing","x"]]', '{}'):
            with self.assertRaises(ValueError):
                grade.apply('starter', patch)
        for task in grade.CONTROLS:
            for arm in sessions.ARMS:
                src, expected = grade.sources(task, arm)
                edit = grade.CONTROLS[task][arm in ('rust', 'enhanced')]
                self.assertEqual(grade.apply(src, json.dumps([edit])), expected)
                self.assertNotEqual(src, expected)

    def test_boundaries(self):
        self.assertEqual(dict(grade.cases('P03'))[(grade.LO, -1)], 0)
        self.assertEqual(dict(grade.cases('P03'))[(-17, 2)], -8)
        self.assertEqual(dict(grade.cases('P04'))[(1, 9999)], 0)
        self.assertEqual(len(dict(grade.cases('P05'))), 1000)

    def test_published_sessions(self):
        path = Path(__file__).resolve().parents[1]/'benchmarks/agent/session-results.json'
        data = json.loads(path.read_text())
        self.assertEqual(grade.summarize(data['trials']), data['summary'])
        for row in data['trials']:
            task, arm = row['task'], row['arm']
            with self.subTest(task=task, arm=arm):
                usage = row['usage']
                self.assertTrue(0 <= usage['cached_input_tokens'] <= usage['input_tokens'])
                self.assertGreater(usage['output_tokens'], 0)
                for field in ('agent_ms', 'setup_ms', 'grade_ms'):
                    self.assertGreater(row[field], 0)
                if row['accepted']:
                    src, control = grade.sources(task, arm)
                    candidate = grade.apply(src, row['answer'])
                    self.assertNotEqual(candidate, src)
                    if candidate != control:
                        digest = hashlib.sha256(candidate.encode()).hexdigest()
                        self.assertIn((task, arm, digest), grade.REVIEWED)
                    self.assertEqual(row['passed_cases'], len(list(grade.cases(task))))
