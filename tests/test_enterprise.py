import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from apl import native_driver


class Enterprise(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = native_driver()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/'sample.apl'
        self.path.write_text(Path('examples/functions.apl').read_text())
        self.worker = subprocess.Popen([self.compiler, 'session', self.path], text=True,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def tearDown(self):
        self.worker.communicate('quit\n', timeout=5)
        self.assertEqual(self.worker.returncode, 0)

    def ask(self, cmd):
        self.worker.stdin.write(cmd+'\n')
        self.worker.stdin.flush()
        return json.loads(self.worker.stdout.readline())

    def test_shared_revision_and_delta(self):
        full = self.ask('focus savings')
        self.assertEqual(set(full['cards']), {'savings','capped'})
        card = self.ask('card savings impl')
        self.assertEqual(card.pop('revision'), full['revision'])
        self.assertEqual(card, full['cards']['savings'])
        self.assertEqual(self.ask('delta savings'), {'unchanged': True})
        self.path.write_text(self.path.read_text().replace('/ 20','/ 21'))
        self.assertEqual(self.ask('delta savings\t1')['status'], 'error')
        patch = self.ask('delta savings')
        self.assertNotEqual(patch['revision'], full['revision'])
        self.assertEqual(list(patch['cards']), ['savings'])
        self.assertTrue(self.ask('delta premium')['reset'])
        self.assertEqual(self.ask('focus unknown')['cards'], {})

    def test_module_refresh_and_recovery(self):
        self.path.write_text('import pay\nfn main() -> Int { return pay_clamp(1) }')
        mod = self.path.with_name('pay.aplm')
        text = Path('examples/workflow/modules/pay.aplm').read_text()
        mod.write_text(text)
        result = self.ask('focus PAY-201')
        self.assertIn('project_revision', result)
        self.assertIn('pay_clamp', self.ask('focus negative payouts')['cards'])
        self.ask('focus PAY-201')
        mod.write_text('invalid')
        self.assertEqual(self.ask('delta PAY-201')['status'], 'error')
        mod.write_text(text.replace('201','211'))
        self.assertEqual(set(self.ask('delta PAY-201')['removed']), {'main','pay_clamp'})
        self.assertIn('pay_clamp', self.ask('focus PAY-211')['cards'])

    def test_context_is_not_proof(self):
        self.path.write_text('fn main() -> Int { return 7 / 0 }')
        self.assertIn('main',self.ask('focus main')['cards'])
        self.assertEqual(self.ask('check')['status'],'error')
        self.path.write_text('fn main() -> Int { return 7 / 1 }')
        self.assertEqual(self.ask('check')['verified'],['main'])
        self.ask('clean')
        self.assertTrue(self.ask('delta main')['reset'])

    def test_reused_callees_still_prove_changed_callers(self):
        src = 'fn half(n: Int) -> Int { requires n >= 0 return n / 2 }\nfn main() -> Int { input x = 2 requires x >= 0 return half(x) }'
        self.path.write_text(src)
        self.assertEqual(self.ask('verify')['verified'],2)
        warm = self.ask('verify')
        self.assertEqual((warm['verified'],warm['reused'],warm['symbolic_inputs']),(0,2,1))
        self.path.write_text(src.replace('half(x)','half(x - 1)'))
        brief = self.ask('verify')['diagnostic']
        full = self.ask('check')['diagnostic']
        self.assertEqual(full['code'],'E011')
        self.assertIn('counterexample',brief)
        self.assertTrue(full.pop('hint'))
        self.assertEqual(full,brief)
        self.path.write_text(src)
        self.assertEqual(self.ask('verify')['verified'],0)

    def test_semantic_batch(self):
        from tools.agent import candidate
        src = self.path.read_bytes()
        edited = candidate(self.compiler,src,{'savings':'pay / 5','premium':'pay / 1000'})
        self.assertEqual(edited,src.replace(b'/ 20',b'/ 5').replace(b'/ 100\n',b'/ 1000\n'))
        with self.assertRaises(ValueError):
            candidate(self.compiler,src,{'premium':'0 } fn escape() -> Int { return 1'})

    def test_notes_fail_closed(self):
        from tools.knowledge import request
        def recall(**kw):
            return request(self.compiler,self.path,'pay',home=self.path.parent,**kw)
        self.assertEqual(recall()['status'],'missing')
        with self.assertRaises(ValueError):
            recall(query='absent',note='unverified')
        self.assertEqual(recall(query='savings',note='one twentieth')['status'],'saved')
        self.assertEqual(recall()['untrusted_note'],'one twentieth')
        self.path.write_text(self.path.read_text().replace('/ 20','/ 19'))
        self.assertEqual(recall(),dict(status='stale',query='savings'))
        self.path.write_text('broken')
        with self.assertRaises(subprocess.CalledProcessError):
            recall()
