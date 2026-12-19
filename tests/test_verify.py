import ctypes.util
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from apl import Parser, run, MAX, Error
from apl_verify import verify


@unittest.skipUnless(ctypes.util.find_library('z3'),'Z3 library unavailable')
class Proofs(unittest.TestCase):
    def test_safety(self):
        for body,expected in [
            ('requires x >= 1 requires x <= 0 return x','inconsistent'),
            ('requires x >= 0 ensures result >= 0 return x - 1','disproved'),
            ('requires x != 0 ensures result == 1 return x / x','proved'),
            ('return x + 1','disproved'),
            ('return 1 / x','disproved'),
            ('ensures result == 0 return (0 - 1) / 2','proved'),
            ('let y = 1 / x requires x > 0 return y','disproved'),
            ('requires x != 0 requires 1 / x <= 1 return x','proved')]:
            program = Parser('fn main() -> Int { let x = 4 '+body+' }').program()
            with self.subTest(body=body):
                self.assertEqual(verify(program,['x'])['status'],expected)

    def test_payroll(self):
        inputs=['pay','rate','cap']
        def load(name):
            return Parser(Path('examples/'+name+'.apl').read_text()).program()
        original=load('payroll')
        report=verify(original,inputs)
        self.assertEqual(report['status'],'disproved')
        safe=load('safe_payroll')
        self.assertEqual(verify(safe,inputs)['status'],'proved')
        case=tuple(report['counterexample'][k] for k in inputs)
        def replay(program,values):
            bindings=[(n,(node[0]._replace(text=str(v)),)) for (n,node),v in zip(program.bindings,values)]
            return run(program._replace(bindings=bindings))
        with self.assertRaises(Error) as ctx:
            replay(original,case)
        self.assertEqual(ctx.exception.info['code'],'E008')
        r=random.Random(7)
        values=[(r.randrange(MAX),r.randrange(10001),r.randrange(MAX)) for _ in range(1000)]
        for p,b,c in values+[case,(MAX,10000,MAX),(0,0,0)]:
            self.assertEqual(replay(safe,(p,b,c)),min(p*b//10000,c))

    @unittest.skipUnless(shutil.which('rustc'),'rustc unavailable')
    def test_build_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary=Path(tmp)/'verified'
            for name,expected in [('payroll',1),('safe_payroll',0)]:
                p=subprocess.run([sys.executable,'apl.py','verify',f'examples/{name}.apl',
                                  '--inputs','pay','rate','cap','--output',binary],capture_output=True)
                self.assertEqual(p.returncode,expected)
                self.assertEqual(binary.exists(),expected==0)
            self.assertEqual(subprocess.check_output([binary]),b'400\n')
