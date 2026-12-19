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
        sp.run([self.compiler, "build", self.source, "-o", self.binary], check=True)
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
