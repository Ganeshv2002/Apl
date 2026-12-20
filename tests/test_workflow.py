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

    def test_effect_limit(self):
        src = b"""fn pair(n: Int) -> Int {
            concurrent { let a = n let b = n }
            return a
        }
        fn wrap(n: Int) -> Int effects {} { return pair(n) }
        fn main() -> Int { return wrap(1) }"""
        with self.assertRaisesRegex(ValueError, 'E035'):
            call(self.compiler, 'ir', src)
        fixed = src.replace(b'effects {}', b'effects {scoped_threads}')
        self.assertIn('scoped_threads', call(self.compiler, 'deps', fixed, 'main')['effects'])

    def test_modules_and_examples(self):
        entry = CAP.parent/'modules/main.apl'
        source, index = w.project.load(self.compiler, entry)
        self.assertEqual(index['pay_clamp']['line'], 2)
        cases = [json.loads(line) for line in w.project.case_path(entry).read_text().splitlines()]
        self.assertEqual(w.check(self.compiler, source, cases)['tests'], 2)
        cases[0]['expected'] = 1
        with self.assertRaisesRegex(ValueError, 'Case 1'):
            w.check(self.compiler, source, cases)
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/'x.apl'
            file.write_text('import x\nfn main() -> Int { return 0 }')
            file.with_suffix('.aplm').write_text('import x\n')
            with self.assertRaisesRegex(ValueError, 'cycle'):
                w.project.load(self.compiler, file)
            file.with_suffix('.aplm').write_text('fn other() -> Int { return 0 }')
            with self.assertRaisesRegex(ValueError, 'prefix'):
                w.project.load(self.compiler, file)

    def test_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/'x.apl'
            with self.assertRaises(ValueError) as caught:
                call(self.compiler, 'check', CAP.read_bytes().replace(b'return min(amount, 400)', b'return 0'))
            for _ in range(2):
                w.project.capture(file, json.loads(str(caught.exception)))
            case = json.loads(w.project.case_path(file).read_text())
            self.assertEqual(case['symbol'], 'cap')
            self.assertEqual(w.check(self.compiler, CAP.read_bytes(), [case])['tests'], 1)

    def test_typed_errors(self):
        for name in ('divide', 'status'):
            path = CAP.with_name(name+'.apl')
            source = path.read_bytes()
            cases = [json.loads(line) for line in w.project.case_path(path).read_text().splitlines()]
            self.assertEqual(w.check(self.compiler, source, cases)['tests'], 3)
            missing = b'Overflow -> I64_MAX' if name == 'divide' else b'AboveLimit -> 400'
            for replacement in [b'', b'Other -> 0', b'Negative -> 0']:
                with self.assertRaisesRegex(ValueError, 'E036'):
                    call(self.compiler, 'ir', source.replace(missing, replacement))
        for expr in (b'Int(status)', b'status + status'):
            with self.assertRaisesRegex(ValueError, 'E036'):
                call(self.compiler, 'ir', source.replace(b'Eligible -> amount', b'Eligible -> '+expr))
        with self.assertRaisesRegex(ValueError, 'E033'):
            call(self.compiler, 'ir', source.replace(b'Eligibility(status)', b'Eligibility(amount)'))

    def test_record_replay(self):
        from argparse import Namespace
        entry = Path('examples/parallel.apl')
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder/'run.json'
            args = Namespace(record=path, replay=None, inputs=[], key=None)
            def execute(src):
                return w.execution.execute(entry, src, self.compiler, w.build, folder, args)
            source = entry.read_bytes()
            actual = execute(source)
            self.assertEqual(len(actual['events']), 4)
            args.record, args.replay = None, path
            with self.assertRaisesRegex(ValueError, 'matching source'):
                execute(source+b'\n')
            trace = json.loads(path.read_text())
            # Force a specific legal schedule even if recording was different.
            trace['events'] = ['+0.2','+0.1','-0.1','-0.2']
            path.write_text(json.dumps(trace))
            replay = execute(source)
            self.assertEqual(replay['events'], trace['events'])
            self.assertEqual(replay['result'], 600)
            trace['events'] = []
            path.write_text(json.dumps(trace))
            with self.assertRaisesRegex(ValueError, 'failed'):
                execute(source)

    def test_policy_and_idempotency(self):
        from argparse import Namespace
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            args = Namespace(record=None, replay=None, inputs=[500], key=None, ledger=folder/'results')
            source = CAP.read_bytes()
            def execute():
                return w.execution.execute(CAP, source, self.compiler, w.build, folder, args)
            with self.assertRaisesRegex(ValueError, 'requires --key'):
                execute()
            args.key = 'pay-9'
            self.assertFalse(execute()['reused'])
            self.assertEqual(execute(), {'result':400,'reused':True})
            args.inputs = [501]
            with self.assertRaisesRegex(ValueError, 'already bound'):
                execute()
            (folder/'x.policy.json').write_text('{"wall_ms":-1}')
            with self.assertRaisesRegex(ValueError, 'wall_ms'):
                w.execution.policy(folder/'x.apl')
            with self.assertRaisesRegex(ValueError, 'wall time'):
                w.execution.run('/bin/sleep', [1], {'wall_ms':10})

    def test_embedded_quickstart_proves(self):
        guide = w.subprocess.check_output([self.compiler, 'help'])
        sample = guide.split(b'\x60\x60\x60')[1]
        self.assertEqual(call(self.compiler, 'check', sample)['status'], 'proved')
