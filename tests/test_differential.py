"""Exercise real compiled helper bodies against the independent interpreter."""
import random
import shutil
import subprocess as sp
import tempfile
import unittest
from pathlib import Path

from apl import run
from reference_parser import Parser


@unittest.skipUnless(shutil.which('rustc'), 'rustc unavailable')
class Differential(unittest.TestCase):
    def test_seeded_helpers(self):
        rng = random.Random(813)
        functions, checks = [], []
        for index in range(1000):
            expr = str(rng.randrange(100))
            for _ in range(4):
                op = rng.choice('+-*/')
                expr = f'({expr} {op} {rng.randrange(1,100)})'
            if index % 2:
                expr = f'if {expr} < 0 {{ 0 }} else {{ {expr} }}'
            program = Parser('fn main() -> Int { return '+expr+' }').program()
            expected = run(program)
            functions.append(f'fn case{index}() -> Int {{ return {expr} }}')
            checks.append(f'assert_eq!(apl_case{index}(), {expected}i64, "seed 813 case {index}");')
        functions.append('fn main() -> Int { return 0 }')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            compiler = root/'aplc'
            src = root/'cases.apl'
            src.write_text('\n'.join(functions))
            sp.run(['rustc','--edition=2021','compiler/aplc.rs','-o',compiler],check=True)
            sp.run([compiler,'check',src],check=True,capture_output=True)
            code = sp.check_output([compiler,'emit-rust',src],text=True)
            helpers, separator, _ = code.partition('fn main() {')
            self.assertTrue(separator)
            harness = helpers+'fn main() {\n'+'\n'.join(checks)+'\n}'
            for flags in ([],['-O']):
                with self.subTest(flags=flags):
                    sp.run(['rustc','--edition=2021',*flags,'-','-o',root/'cases'],
                           input=harness,text=True,check=True)
                    sp.run([root/'cases'],check=True)
