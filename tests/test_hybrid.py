import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from apl import Error, Parser, inspect_program, rename, run

SOURCE = Path('examples/payroll.apl').read_text()


class HybridTests(unittest.TestCase):
    def test_intent_and_inspection(self):
        program = Parser(SOURCE).program()
        view = inspect_program(program, SOURCE)
        self.assertEqual(view['requires'][0], ['>=', 'pay', 0])
        self.assertEqual(view['ensures'][-1], ['<=', 'result', 'cap'])
        self.assertIn('cents', view['intent'][0])
        altered = SOURCE.replace('Calculate a contribution', 'Return zero')
        self.assertEqual(run(Parser(altered).program()), 400)

    def test_rename(self):
        src = SOURCE.replace('let pay', 'let payment = 1 let pay')
        out = rename(src, Parser(src).program(), 'cap', 'limit')
        self.assertIn('respecting the cap.', out)
        self.assertIn('result <= limit', out)
        self.assertEqual(run(Parser(out).program()), 400)
        for name in ['payment', 'ensures', '2x']:
            with self.assertRaises(Error):
                rename(src, Parser(src).program(), 'pay', name)

    def test_syntax(self):
        for body in ['requires result > 0 return 1', 'ensures result return 1',
                     'return result', 'let requires = 1 return 0']:
            with self.assertRaises(Error):
                Parser('fn main() -> Int { ' + body + ' }').program()

    def test_runtime(self):
        for body, code in [('requires 1 == 2 return 1 / 0', 'E011'),
                           ('ensures result != 1 return 1', 'E012')]:
            with self.assertRaises(Error) as ctx:
                run(Parser('fn main() -> Int { ' + body + ' }').program())
            self.assertEqual(ctx.exception.info['code'], code)

    @unittest.skipUnless(shutil.which('rustc'), 'rustc unavailable')
    def test_native_rejections(self):
        from reference_codegen import emit_rust
        with tempfile.TemporaryDirectory() as work:
            src = Path(work) / 'test.rs'
            exe = Path(work) / 'test'
            for broken, code in [(SOURCE.replace('rate = 500','rate = 10001'), 'E011'),
                                 (SOURCE.replace('return min','return 1 + min'), 'E012')]:
                src.write_text(emit_rust(Parser(broken).program()))
                subprocess.run(['rustc','-O',str(src),'-o',str(exe)], check=True)
                result = subprocess.run([str(exe)], capture_output=True, text=True)
                self.assertEqual((result.returncode,result.stderr.strip()), (1,code))
