import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from apl import Error, Parser, run, MAX
from reference_codegen import emit_rust


def parse(body):
    return Parser('fn main() -> Int { ' + body + ' }').program()


class LanguageTests(unittest.TestCase):
    def test_programs(self):
        for path, expected in [('hello', 42), ('payroll', 400)]:
            source = Path(f'examples/{path}.apl').read_text()
            self.assertEqual(run(Parser(source).program()), expected)

    def test_math(self):
        for expr, value in [('2 + 4 * 5', 22), ('(2 + 4) * 5', 30),
                            ('8 - 3 - 2', 3), ('(0 - 7) / 3', -2),
                            ('min(10005 * 500 / 10000, 600)', 500)]:
            with self.subTest(expr=expr):
                self.assertEqual(run(parse('return ' + expr)), value)

    def test_failures(self):
        for body, code in [('return missing', 'E005'), ('let x = 1 let x = 2 return x', 'E003'),
                           ('return 1 / 0', 'E007'), (f'return {MAX} + 1', 'E008'),
                           (f'return {MAX+1}', 'E004'), ('return 1 2', 'E001'),
                           ('return @', 'E006'), ('let return = 2 return 2', 'E002')]:
            with self.subTest(body=body), self.assertRaises(Error) as ctx:
                run(parse(body))
            self.assertEqual(ctx.exception.info['code'], code)

    def test_location(self):
        with self.assertRaises(Error) as ctx:
            parse('// comment\nreturn missing')
        self.assertEqual(ctx.exception.info['line'], 2)
        self.assertEqual(ctx.exception.info['column'], 8)

    def test_codegen(self):
        output = emit_rust(parse('let match = 01 return match * 2'))
        self.assertIn('let v_match = 1i64;', output)
        self.assertIn('.checked_mul(2i64)', output)

    @unittest.skipUnless(shutil.which('rustc'), 'rustc unavailable')
    def test_native(self):
        with tempfile.TemporaryDirectory() as work:
            src = Path(work) / 'test.rs'
            binary = Path(work) / 'native'
            for file in Path('examples').glob('*.apl'):
                program = Parser(file.read_text()).program()
                src.write_text(emit_rust(program))
                subprocess.run(['rustc', str(src), '-O', '-o', str(binary)], check=True)
                self.assertEqual(int(subprocess.check_output([str(binary)])), run(program))
