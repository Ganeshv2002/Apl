import json
from pathlib import Path
import random
import shutil
import subprocess as sp
import tempfile
import unittest

from apl import Error, Parser, emit_rust, run


@unittest.skipUnless(shutil.which("rustc"), "rustc unavailable")
class Compiler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.source = Path(work.name) / "input.apl"
        cls.binary = Path(work.name) / "output"
        cls.compiler = Path(work.name) / "aplc"
        sp.run(["rustc", "--edition=2021", "-O", "compiler/aplc.rs", "-o", cls.compiler], check=True)

    def emit(self, code):
        self.source.write_text(code)
        return sp.run([self.compiler, "emit-rust", self.source], text=True, capture_output=True)

    def test_equivalence(self):
        rng = random.Random(17)
        programs = [p.read_text() for p in Path("examples").glob("*.apl")]
        for _ in range(100):
            expr = "v"
            for _ in range(5):
                expr = f"({expr} {rng.choice('+-*/')} {rng.randrange(1,100)})"
            programs.append("fn main() -> Int { let v = 05 requires v >= 1 requires v <= 5 "
                            "ensures result != 99 return min(" + expr + ", 30) }")
        for s in programs:
            self.assertEqual(self.emit(s).stdout, emit_rust(Parser(s).program())+"\n")

    def test_diagnostics(self):
        for body in ["let a = 1 let a = 2 return a", "return x", "return @", "return 1 2",
                     "let let = 1 return 0", "requires 1 return 0", "return 9223372036854775808"]:
            code = "fn main() -> Int { // π\n " + body + " }"
            with self.assertRaises(Error) as ctx:
                Parser(code).program()
            diagnostic = json.loads(self.emit(code).stderr)
            for k in ["code", "line", "column"]:
                self.assertEqual(diagnostic[k], ctx.exception.info[k])

    def test_runtime(self):
        for value in ["0","10000","10001","0-1"]:
            self.compare(f"let x = {value} requires x >= 0 requires x <= 10000 return x")
        self.compare("let x = 0 requires x >= 1 requires x <= 1 / 0 return x")
        self.compare("let x = 3 requires x >= 2 requires x <= 1 return x")
        self.compare("ensures result >= 0 ensures result <= 4 return 5")
        self.compare("return 9223372036854775807 + 1")
        self.compare("return 1 / 0")

    def compare(self, body):
        code = "fn main() -> Int { "+body+" }"
        self.source.write_text(code)
        # Exercise runtime defenses through explicit source export, even for
        # invalid programs rejected by the ordinary build gate.
        generated = self.emit(code)
        self.assertEqual(generated.returncode,0)
        sp.run(["rustc","--edition=2021","-O","-","-o",self.binary],
               input=generated.stdout,text=True,check=True)
        actual = sp.run([self.binary], capture_output=True, text=True)
        try:
            expected = run(Parser(code).program())
        except Error as e:
            self.assertNotEqual(actual.returncode, 0)
            code = e.info["code"]
            self.assertIn("arithmetic error" if code in ("E007","E008") else code, actual.stderr)
        else:
            self.assertEqual(actual.returncode, 0)
            self.assertEqual(int(actual.stdout), expected)

    def test_context(self):
        s = Path("examples/payroll.apl").read_text()
        self.source.write_text(s)
        info = json.loads(sp.check_output([self.compiler,"context",self.source]))
        self.assertEqual(info['context'], Parser(s).program().context)
        self.assertEqual(info['code'],s[s.index('fn main'):])
        self.assertEqual(self.emit(s).stdout, self.emit(info['code']).stdout)
        for bad in [s.replace('business "', 'intent "'), s.replace('intent "', 'other "'),
                    'context {} fn main() -> Int { return 1 }']:
            self.assertEqual(json.loads(self.emit(bad).stderr)['code'],'E015')
            with self.assertRaises(Error):
                Parser(bad).program()

    def test_concurrency(self):
        for body, code in [
            ('let x = 1','E016'),
            ('let x = 1 let y = x','E005'),
            ('let x = 1 let x = 2','E003'),
            (' '.join(f'let x{i} = {i}' for i in range(9)),'E016')]:
            s='fn main() -> Int { concurrent { '+body+' } return 0 }'
            with self.assertRaises(Error) as ctx:
                Parser(s).program()
            self.assertEqual(ctx.exception.info['code'],code)
            self.assertEqual(json.loads(self.emit(s).stderr)['code'],code)
        self.compare('concurrent { let x = 1 let y = 2 } concurrent { let a = x+1 let b = y+1 } return a*b')
        self.compare('concurrent { let x = 1 / 0 let y = 3 } return x+y')
        s=Path('examples/parallel.apl').read_text()
        rust=self.emit(s).stdout
        self.assertEqual(rust,emit_rust(Parser(s).program())+'\n')
        # Block both workers at a barrier. Serial execution would time out.
        self.assertEqual(rust.count('scope.spawn(move || '),2)
        probe=rust.replace('fn main() {','fn main() { let b = &std::sync::Barrier::new(2);')
        probe=probe.replace('scope.spawn(move || ', 'scope.spawn(move || { b.wait(); ').replace(
            '.expect("arithmetic error"));','.expect("arithmetic error") });')
        sp.run(['rustc','--edition=2021','-O','-','-o',self.binary],input=probe,text=True,check=True)
        self.assertEqual(sp.check_output([self.binary],timeout=5),b'600\n')

    def test_native_gate_before_backend(self):
        import os
        # Neither a backend nor a program runner is available via PATH.
        minimal = dict(os.environ, PATH='')
        for body,code in [
            ('return 1 / 0','E007'),
            ('return 9223372036854775807 + 1','E008'),
            ('requires 1 == 0 return 1','E011'),
            ('ensures result == 0 return 1','E012'),
            ('input x = 1 requires x >= 0 ensures result >= 0 return x - 1','E012'),
            ('input x = 1 return x + 1','E017'),
            ('input x = 1 return 1 / x','E017'),
            ('input x = 1 + 1 return x','E019'),
            ('input x = 1 concurrent { let y = 1 / x let z = 2 } return y+z','E017')]:
            self.source.write_text('fn main() -> Int {\n'+body+'\n}')
            out=self.source.with_suffix('.blocked')
            proc=sp.run([self.compiler,'build',self.source,'-o',out],env=minimal,capture_output=True)
            self.assertNotEqual(proc.returncode,0)
            error=json.loads(proc.stderr)
            self.assertEqual((error['code'],error['line']),(code,2))
            self.assertFalse(out.exists())
        for body in ['input x = 1 requires x != 0 return x / x',
                     'input x = 1 requires x != 0 requires 1 / x <= 1 return x',
                     'input x = 1 requires x >= 0 requires x <= 10 ensures result <= 20 return x*2']:
            self.source.write_text('fn main() -> Int { '+body+' }')
            info=json.loads(sp.check_output([self.compiler,'check',self.source],env=minimal))
            self.assertEqual(info,dict(status='proved',symbolic_inputs=1))

    def test_symbolic_payroll(self):
        s=Path('examples/payroll.apl').read_text().replace('    let ','    input ')
        self.source.write_text(s)
        bad=sp.run([self.compiler,'check',self.source],capture_output=True)
        err=json.loads(bad.stderr)
        self.assertEqual(err['code'],'E017')
        case=err['counterexample']
        self.assertGreater(case['pay']*case['rate'],2**63-1)
        sp.run([self.compiler,'build','examples/safe_payroll.apl','-o',self.binary],check=True)
        self.assertEqual(sp.check_output([self.binary]),b'400\n')
