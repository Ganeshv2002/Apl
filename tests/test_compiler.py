import json
from pathlib import Path
import random
import shutil
import subprocess as sp
import tempfile
import unittest

from apl import Error, Parser, run
from reference_codegen import emit_rust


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

    def test_functions(self):
        src=Path('examples/functions.apl').read_text()
        program=Parser(src).program()
        self.assertEqual(run(program),500)
        self.assertEqual(self.emit(src).stdout,emit_rust(program)+'\n')
        info=json.loads(sp.check_output([self.compiler,'context',self.source]))
        self.assertEqual(info['functions'][1]['calls'],['savings'])
        self.assertEqual(info['functions'][-1]['calls'],['capped','premium'])
        sp.run([self.compiler,'build',self.source,'-o',self.binary],check=True)
        self.assertEqual(sp.check_output([self.binary]),b'500\n')
        for broken, code in [
            (src.replace('pay / 20','pay + 1'),'E017'),
            (src.replace('pay >= 0','pay >= 1',1),'E011'),
            (src.replace('savings(pay)','savings()'),'E022'),
            (src.replace('savings(pay)','capped(pay, limit)'),'E021'),
            (src.replace('pay / 20','premium(pay)'),'E021'),
            (src.replace('requires pay >= 0','requires pay >= 0 requires pay < 0',1),'E020'),
            (src.replace('fn premium','fn savings'),'E023')]:
            with self.subTest(code=code):
                self.source.write_text(broken)
                err=sp.run([self.compiler,'check',self.source],capture_output=True)
                self.assertEqual(json.loads(err.stderr)['code'],code)

    def test_incremental_edits(self):
        original=Path('examples/functions.apl').read_text()
        with sp.Popen([self.compiler,'session',self.source],stdin=sp.PIPE,stdout=sp.PIPE,text=True) as proc:
            def edit(src,command='check'):
                self.source.write_text(src)
                print(command,file=proc.stdin,flush=True)
                return json.loads(proc.stdout.readline())

            try:
                all_names=['savings','capped','premium','main']
                self.assertEqual(edit(original)['verified'],all_names)
                self.assertEqual(edit('// moved\n'+original)['reused'],all_names)
                change=original.replace('pay / 20','pay / 50')
                report=edit(change)
                self.assertEqual(report['verified'],['savings','capped','main'])
                self.assertEqual(report['reused'],['premium'])
                self.assertEqual(edit(change,'build '+str(self.binary))['verified'],[])
                self.assertEqual(sp.check_output([self.binary]),b'300\n')
                previous=self.binary.read_bytes()
                for broken,code in [(change.replace('pay / 50','pay + 1'),'E017'),
                                    (change.replace('pay >= 0','pay > 0',1),'E011'),
                                    (change.replace('savings(pay)','gone(pay)'),'E021'),
                                    (change[:-4],'E001')]:
                    bad=edit(broken,'build '+str(self.binary))
                    self.assertEqual(bad['diagnostic']['code'],code)
                    self.assertEqual(previous,self.binary.read_bytes())
                    self.assertEqual(edit(change)['reused'],all_names)
                rewired=change.replace('savings(pay)','min(pay, 500)')
                self.assertEqual(edit(rewired)['verified'],['capped','main'])
                # Removing an unused dependency must evict its proof.
                removed=rewired[rewired.index('fn capped'):]
                # Topological declaration order still applies. Move premium first.
                before=removed.index('fn premium')
                after=removed.index('fn main')
                removed=removed[before:after]+removed[:before]+removed[after:]
                report=edit(removed)
                self.assertEqual(report['removed'],['savings'])
                self.assertEqual(edit(removed,'clean')['verified'],['premium','capped','main'])
            finally:
                print('quit',file=proc.stdin,flush=True)

    def test_incremental_contract_edges(self):
        src='''fn threshold() -> Int { return 1 }
fn test(x: Int) -> Int { requires x >= threshold() return x }
fn amount() -> Int { return 1 }
fn main() -> Int {
    concurrent { let x = amount() let y = 2 }
    ensures result >= threshold()
    return test(x) + y
}'''
        with sp.Popen([self.compiler,'session',self.source],stdin=sp.PIPE,stdout=sp.PIPE,text=True) as proc:
            def check(s):
                self.source.write_text(s)
                print('check',file=proc.stdin,flush=True)
                return json.loads(proc.stdout.readline())
            try:
                self.assertEqual(check(src)['status'],'proved')
                lower=src.replace('return 1','return 0',1)
                self.assertEqual(check(lower)['verified'],['threshold','test','main'])
                self.assertEqual(check(lower.replace('return 1','return 2'))['verified'],['amount','main'])
                self.assertEqual(check(src.replace('return 1','return 2',1))['diagnostic']['code'],'E011')
            finally:
                print('quit',file=proc.stdin,flush=True)

    def test_path_sensitive_proofs(self):
        from apl_verify import verify
        for body, error in [
            ('if x == 0 { 0 } else { 100 / x }', None),
            ('if x != 0 { 1 / x } else { 1 / 0 }', 'E017'),
            ('if x >= 0 { if x > 0 { 1 / x } else { 0 } } else { 0 }', None),
            ('if x == 0 { 0 } else { x + 1 }','E017'),
            ('if x == 0 { 1 } else { if x == 1 { 10 } else { 100 / x } }',None),
            ('if x == 0 { 0 } else { safe(x) }',None),
            ('if x == 1 { safe(x) } else { safe(x) }','E011'),
            ('if x == 0 { 0 } else { 1 / x } + 1',None),
        ]:
            with self.subTest(expr=body):
                src = ('fn safe(d: Int) -> Int { requires d != 0 return 1 / d } '
                       'fn main() -> Int { input x = 1 return '+body+' }')
                program = Parser(src).program()
                self.assertEqual(verify(program,program.inputs)['status'],'disproved' if error else 'proved')
                self.assertEqual(self.emit(src).stdout,emit_rust(program)+'\n')
                check=sp.run([self.compiler,'check',self.source],capture_output=True)
                if error:
                    self.assertEqual(json.loads(check.stderr)['code'],error)
                else:
                    self.assertEqual(check.returncode,0,check.stderr)
        self.compare('return if 1 == 1 { 42 } else { 1 / 0 }')
        self.compare('return if 1 == 0 { 1 / 0 } else { 42 }')

    def test_record_inputs_and_oracle(self):
        from apl_verify import verify
        src=Path('examples/invoice.apl').read_text()
        program=Parser(src).program()
        self.assertEqual(verify(program,program.inputs)['status'],'proved')
        self.source.write_text(src)
        info=json.loads(sp.check_output([self.compiler,'context',self.source]))
        self.assertEqual(info['records'],{'Invoice':['subtotal','credit']})
        sp.run([self.compiler,'build',self.source,'-o',self.binary],check=True)
        rng=random.Random(2026)
        maximum=2**63-1
        cases=[(a,b) for a in [0,1,maximum] for b in [0,1,maximum]]
        cases.extend((rng.randrange(2**63),rng.randrange(2**63)) for _ in range(100))
        for a,b in cases:
            expected=max(a-b,0)
            self.assertEqual(run(program,values=[a,b]),expected)
            self.assertEqual(int(sp.check_output([self.binary,str(a),str(b)])),expected)
        for args,code in [(['1'],'E029'),(['1','0','0'],'E029'),(['bad','1'],'E029'),
                          ([str(2**63),'1'],'E029'),(['-1','1'],'E011')]:
            result=sp.run([self.binary,*args],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(result.stderr.strip(),code)

    def test_data_errors(self):
        src=Path('examples/invoice.apl').read_text()
        batch=Path('examples/batch.apl').read_text()
        for bad,code in [
            (src.replace('credit: Int','subtotal: Int'),'E027'),
            (src.replace('bill.credit','bill.missing'),'E028'),
            (src.replace('subtotal: total','credit: total'),'E028'),
            (src.replace('due(current)','due(total)'),'E028'),
            ('record Other { subtotal: Int, credit: Int } '+src.replace('= Invoice','= Other'),'E028'),
            (src.replace('bill: Invoice','bill: Unknown'),'E027'),
            (src.replace('return due(current)','return current'),'E028'),
            (batch.replace('amounts[0]','amounts[3]'),'E030'),
            (batch.replace('amounts[0]','amounts[last]'),'E030'),
            (batch.replace('10, 20, last',''),'E030'),
            (batch.replace('10, 20, last',','.join(['1']*65)),'E030'),
            (batch.replace(', add)',', unknown)'),'E021'),
            (batch.replace('requires last >= 0','input n = len(amounts) requires last >= 0'),'E019')
        ]:
            with self.subTest(code=code,source=bad):
                with self.assertRaises(Error) as ctx:
                    Parser(bad).program()
                self.assertEqual(ctx.exception.info['code'],code)
                self.assertEqual(json.loads(self.emit(bad).stderr)['code'],code)

    def test_fold_verification(self):
        from apl_verify import verify
        batch=Path('examples/batch.apl').read_text()
        program=Parser(batch).program()
        self.assertEqual(run(program,values=[10000]),10030)
        self.assertEqual(verify(program,program.inputs)['status'],'proved')
        self.source.write_text(batch)
        sp.run([self.compiler,'build',self.source,'-o',self.binary],check=True)
        self.assertEqual(sp.check_output([self.binary,'10000']),b'10030\n')
        unsafe=batch.replace('requires last <= 10000','')
        program=Parser(unsafe).program()
        self.assertEqual(verify(program,program.inputs)['status'],'disproved')
        self.source.write_text(unsafe)
        self.assertEqual(json.loads(sp.run([self.compiler,'check',self.source],capture_output=True).stderr)['code'],'E011')

    def test_incremental_layout_and_fold(self):
        src=Path('examples/invoice.apl').read_text()
        batch=Path('examples/batch.apl').read_text()
        with sp.Popen([self.compiler,'session',self.source],stdin=sp.PIPE,stdout=sp.PIPE,text=True) as proc:
            def edit(code):
                self.source.write_text(code)
                print('check',file=proc.stdin,flush=True)
                return json.loads(proc.stdout.readline())
            try:
                self.assertEqual(edit(src)['verified'],['due','main'])
                changed=src.replace('subtotal: Int, credit: Int','credit: Int, subtotal: Int').replace(
                    'subtotal: total, credit: credit','credit: credit, subtotal: total')
                self.assertEqual(edit(changed)['verified'],['due','main'])
                self.assertEqual(edit(changed.replace('bill.credit >= bill.subtotal','bill.credit < bill.subtotal'))['diagnostic']['code'],'E012')
                self.assertEqual(edit(changed)['reused'],['due','main'])
                self.assertEqual(edit(batch)['verified'],['add','main'])
                self.assertEqual(edit(batch.replace('acc + item','item + acc'))['verified'],['add','main'])
            finally:
                print('quit',file=proc.stdin,flush=True)

    def test_usage_snippets_and_examples(self):
        from apl_verify import verify
        from apl_context import locate
        docs=Path('docs/usage.md').read_text()
        snippets=[part.split('```')[0] for part in docs.split('```rust\n')[1:]]
        self.assertEqual(len(snippets),3)
        self.assertEqual(run(Parser(snippets[0]).program()),180)
        self.assertEqual(run(Parser(snippets[2]).program()),900)
        self.assertIn(snippets[1].strip(),Path('examples/ratio.apl').read_text())
        wrong=snippets[0].replace('10, 500','10, 501')
        self.source.write_text(wrong)
        self.assertEqual(run(Parser(wrong).program()),180)
        self.assertEqual(json.loads(sp.run([self.compiler,'check',self.source],capture_output=True).stderr)['code'],'E012')
        card=locate('.','outstanding amount invoice')['items'][0]
        self.assertEqual(card['id'],'examples/invoice.apl')
        self.assertIn('Excess credit',card['business'])
        for src in [snippets[0],snippets[2],*(p.read_text() for p in Path('examples').glob('*.apl'))]:
            program=Parser(src).program()
            self.assertEqual(verify(program,program.inputs)['status'],'proved')
            self.source.write_text(src)
            self.assertEqual(json.loads(sp.check_output([self.compiler,'check',self.source]))['status'],'proved')

    def test_example_contracts_reject_wrong_answers(self):
        from apl_verify import verify
        invoice = Path('examples/invoice.apl').read_text()
        batch = Path('examples/batch.apl').read_text()
        for source, old, wrong in [
            (invoice, 'bill.subtotal - bill.credit }','0 }'),
            (batch, 'return fold(amounts, 0, add)', 'return amounts[0]'),
            (batch, 'return acc + item', 'return acc')]:
            bad = source.replace(old, wrong)
            self.assertNotEqual(source, bad)
            program = Parser(bad).program()
            self.assertEqual(verify(program, program.inputs)['status'], 'disproved')
            self.source.write_text(bad)
            check = sp.run([self.compiler, 'check', self.source], capture_output=True)
            self.assertEqual(json.loads(check.stderr)['code'],'E012')

    def test_python_export_uses_native_diagnostics(self):
        import sys
        for src in [Path('examples/invoice.apl').read_text(), 'fn main() -> Int { return missing }']:
            native = self.emit(src)
            client = sp.run([sys.executable,'apl.py','emit-rust',self.source],capture_output=True,text=True)
            self.assertEqual((client.returncode,client.stdout,client.stderr),
                             (native.returncode,native.stdout,native.stderr))

    def query(self,action,source,*args):
        self.source.write_text(source)
        raw=sp.check_output([self.compiler,action,self.source,*args])
        return json.loads(raw)

    def test_native_ir_and_reference(self):
        from reference_parser import Parser as Frozen
        from apl import inspect_program
        for path in sorted(Path('examples').glob('*.apl')):
            src=path.read_text()
            old=Frozen(src).program()
            current=Parser(src).program()
            self.assertEqual(inspect_program(old,src),inspect_program(current,src))
            self.assertEqual(run(old),run(current))
        info=self.query('ir',Path('examples/invoice.apl').read_text())
        self.assertEqual(info['schema'],1)
        due=info['functions'][0]
        self.assertEqual(due['types'],['Invoice'])
        self.assertEqual(due['value'][0::2][:2],['Int','if'])
        self.assertEqual(due['value'][3][0],'Bool')
        self.assertEqual(due['ensures'][0][0],'Bool')
        self.assertEqual(due['params'],['bill.subtotal','bill.credit'])

    def test_dependencies_and_captures(self):
        src=Path('examples/functions.apl').read_text()
        savings=self.query('deps',src,'savings')
        self.assertEqual(savings['signature'],'fn savings(pay: Int) -> Int')
        self.assertEqual(savings['contracts'],['requires pay >= 0','ensures result >= 0'])
        self.assertEqual(savings['callers'],['capped'])
        self.assertEqual(savings['recheck'],['capped','main','savings'])
        self.assertEqual(savings['verification'],'not-run')
        main=self.query('deps',src,'main')
        self.assertEqual(main['dependencies'],['capped','premium','savings'])
        self.assertEqual(main['effects'],['args','stdout'])
        unknown=sp.run([self.compiler,'deps',self.source,'absent'],capture_output=True)
        self.assertEqual(json.loads(unknown.stderr)['code'],'E031')
        src="""// π
fn floor_value() -> Int { return 0 }
fn parallel(v: Int) -> Int {
    concurrent { let a = v / 2 let b = v / 3 }
    ensures result >= floor_value()
    return a
}
fn main() -> Int { return parallel(12) }"""
        report=self.query('deps',src,'parallel')
        self.assertEqual(report['captures'],[['v']])
        self.assertEqual(report['calls'],['floor_value'])
        self.assertEqual(report['effects'],['scoped_threads'])
        self.assertTrue(src.encode()[slice(*report['bytes'])].startswith(b'fn parallel'))
        self.assertEqual(self.query('deps',src,'main')['effects'],['scoped_threads','stdout'])
        self.assertEqual(self.query('deps',src,'floor_value')['recheck'],['floor_value','main','parallel'])
        bad=src.replace('let b = v','let b = a')
        self.source.write_text(bad)
        err=sp.run([self.compiler,'ir',self.source],capture_output=True)
        self.assertEqual(json.loads(err.stderr)['code'],'E005')

    def test_fold_inference_from_body(self):
        src="""fn op(v: Int, x: Int) -> Int {
            requires v >= 0 requires v <= 100 requires x >= 0 requires x <= 10
            return EXPR
        }
        fn main() -> Int { let data = [1,2,3] return fold(data, 10, op) }"""
        for expr,label in [('v + x','sum'),('x + v','sum'),('v - x','subtract'),
                           ('x * v','product'),('min(v,x)','minimum'),('v + 3','stride'),
                           ('v / 2','bounds-only'),('v + x + 1','bounds-only')]:
            with self.subTest(expr=expr):
                info=self.query('invariants',src.replace('EXPR',expr))
                fold=info['folds'][0]
                self.assertEqual(fold['pattern'],label)
                self.assertEqual(fold['invariant'] is None,label=='bounds-only')
                self.assertEqual(fold['length'],3)
                self.assertEqual(fold['decreases'],'length - i')
        self.source.write_text(src.replace('EXPR','v + x').replace('1,2,3','1,11,3'))
        bad=sp.run([self.compiler,'invariants',self.source],capture_output=True)
        self.assertNotEqual(bad.returncode,0)
        self.assertFalse(bad.stdout)
        self.assertEqual(json.loads(bad.stderr)['code'],'E011')

    def test_scalar_rename_preserves_context(self):
        src=Path('examples/payroll.apl').read_text().replace('let cap','// cap\n    let cap')
        self.source.write_text(src)
        updated=sp.check_output([self.compiler,'rename',self.source,'cap','ceiling'],text=True)
        self.assertIn('// cap',updated)
        self.assertEqual(src.split('fn main')[0],updated.split('fn main')[0])
        self.assertEqual(run(Parser(updated).program()),400)
        self.assertEqual(self.source.read_text(),src)

    def test_persistent_cache(self):
        import os
        src=Path('examples/functions.apl').read_text()
        with tempfile.TemporaryDirectory() as home:
            def check(source):
                self.source.write_text(source)
                return sp.run([self.compiler,'cached',self.source],env=dict(os.environ,HOME=home),
                              text=True,capture_output=True)
            self.assertEqual(len(json.loads(check(src).stdout)['verified']),4)
            self.assertEqual(json.loads(check('// moved\n'+src).stdout)['verified'],[])
            self.assertEqual(json.loads(check(src.replace('pay / 20','pay / 10')).stdout)['reused'],['premium'])
            self.assertNotEqual(check(src.replace('pay / 20','pay / 0')).returncode,0)
            self.assertEqual(len(json.loads(check(src.replace('pay / 20','pay / 10')).stdout)['reused']),4)
            next((Path(home)/'.apl-verified-v1').iterdir()).write_text('bad cache')
            self.assertEqual(len(json.loads(check(src).stdout)['verified']),4)

    def test_agent_context(self):
        from tools.agent import describe, revision
        source=b'// note\nfn main() -> Int { let x = 3 return x + 2 // preserve\n}'
        card=describe(self.compiler,source,'main')
        self.assertEqual(card['calculation'],'x + 2')
        self.assertEqual(card['revision'],revision(source))
        self.assertEqual(card['authored'],{})
        self.assertEqual(card['verification'],'not-run')
        with self.assertRaises(ValueError):
            describe(self.compiler,source,'missing')

    def test_atomic_edit(self):
        from tools.agent import revision,edit
        src=Path('examples/functions.apl').read_bytes()
        self.source.write_bytes(src)
        patch=dict(revision=revision(src),returns={'savings':'pay / 25','premium':'pay / 200'})
        self.assertEqual(edit(self.compiler,self.source,patch)['status'],'preview')
        self.assertEqual(self.source.read_bytes(),src)
        for bad in ['pay / 0','pay } fn injected() -> Int { return 0','missing','pay + 1']:
            with self.assertRaises(ValueError):
                edit(self.compiler,self.source,dict(patch,returns={'savings':'pay / 25','premium':bad}),True)
            self.assertEqual(self.source.read_bytes(),src)
        result=edit(self.compiler,self.source,patch,True)
        new=self.source.read_bytes()
        self.assertEqual(result['revision'],revision(new))
        self.assertEqual(new,src.replace(b'pay / 20',b'pay / 25').replace(b'pay / 100',b'pay / 200'))
        with self.assertRaisesRegex(ValueError,'Stale'):
            edit(self.compiler,self.source,patch,True)

    def test_contract_audit(self):
        from tools.agent import audit
        src=Path('examples/invoice.apl').read_bytes()
        weak=src.replace(b'ensures result == bill.subtotal - min(bill.credit, bill.subtotal)',b'')
        finding=audit(self.compiler,weak,'due')
        self.assertEqual(finding['verdict'],'weak')
        self.assertEqual(finding['probes'][0]['status'],'survived')
        self.assertIn('bill.credit',finding['probes'][0]['witness'])
        self.assertEqual(audit(self.compiler,src,'due')['verdict'],'no-witness')
        same=b'fn main() -> Int { ensures result == 0 return 0 }'
        self.assertEqual(audit(self.compiler,same,'main')['probes'][0]['status'],'equivalent')
        with self.assertRaises(ValueError):
            audit(self.compiler,same.replace(b'return 0',b'return 1'),'main')

    def test_agent_syntax(self):
        src=Path('examples/agent/guards.apl').read_text()
        self.source.write_text(src)
        info=json.loads(sp.check_output([self.compiler,'check',self.source]))
        self.assertEqual(info,dict(status='proved',symbolic_inputs=2))
        built=json.loads(sp.check_output([self.compiler,'build',self.source,'-o',self.binary]))
        self.assertEqual((built['status'],built['scope']),('proved','all admissible i64 inputs'))
        program=Parser(src).program()
        for args,expected in [((7,2),3),((7,0),0),((-9,3),0),((2**63-1,-1),0),((100,-3),0)]:
            native=sp.run([self.binary,*map(str,args)],capture_output=True,text=True,check=True)
            self.assertEqual(int(native.stdout),expected)
            self.assertEqual(run(program,values=args),expected)
        cases={
            'return div_or(a, b, 7)':[((7,2),3),((7,0),7),((-2**63,-1),7),((-2**63,1),-2**63),((-7,2),-3)],
            'return max(a, b) - min(a, b) / 2':[((4,9),7),((-4,-9),0),((-4,-10),1)],
            'return if a > 0 && b > 0 || a == I64_MIN { 1 } else { 0 }':[((1,1),1),((1,0),0),((-2**63,0),1),((0,5),0)],
            'return if a == I64_MAX || b == I64_MIN { 1 } else { 2 }':[((2**63-1,0),1),((0,-2**63),1),((3,3),2)],
        }
        for body,expected in cases.items():
            if 'max(a, b) -' in body:
                head='requires a >= 0 - 100 && a <= 100 requires b >= 0 - 100 && b <= 100 '
            else:
                head=''
            text='fn main() -> Int { input a = 1 input b = 1 '+head+body+' }'
            self.source.write_text(text)
            sp.run([self.compiler,'build',self.source,'-o',self.binary],check=True,capture_output=True)
            program=Parser(text).program()
            for args,value in expected:
                out=sp.run([self.binary,*map(str,args)],capture_output=True,text=True,check=True)
                self.assertEqual((body,int(out.stdout)),(body,value))
                self.assertEqual(run(program,values=args),value)
        for body,code in [('input a = 1 requires a >= 0 || a <= 9 return a','E010'),
                          ('input a = 1 return div_or(a, 2)','E001'),
                          ('input a = 1 return max(a)','E001'),
                          ('input a = 1 return -a','E006'),
                          ('input a = 1 let max = 2 return a','E002'),
                          ('input a = 1 requires a <= 10 && a >= 0 return a * I64_MAX','E017')]:
            self.source.write_text('fn main() -> Int { '+body+' }')
            bad=sp.run([self.compiler,'check',self.source],capture_output=True,text=True)
            self.assertNotEqual(bad.returncode,0,body)
            self.assertEqual(json.loads(bad.stderr)['code'],code,body)

    def test_diagnostic_details(self):
        def error(text):
            self.source.write_text(text)
            bad=sp.run([self.compiler,'check',self.source],capture_output=True,text=True)
            self.assertNotEqual(bad.returncode,0)
            return json.loads(bad.stderr)
        zero=error('fn main() -> Int { input a = 7 input b = 2 return a / b }')
        self.assertEqual((zero['code'],zero['message'],zero['counterexample']['b']),('E017','Possible division by zero',0))
        self.assertIn('div_or',zero['hint'])
        over=error('fn main() -> Int { input a = 7 requires a != 0 return I64_MIN / a }')
        self.assertEqual((over['code'],over['message'],over['counterexample']),('E017','Possible signed 64-bit overflow',{'a':-1}))
        call=error('fn quote(q: Int) -> Int {\n    requires q >= 0\n    return q / 2\n}\nfn main() -> Int { input raw = 18 return quote(raw) }')
        self.assertEqual((call['code'],call['violated'],call['counterexample']),('E011','quote: requires q >= 0',{'raw':-1}))
        post=error('fn main() -> Int { input raw = 1 ensures result >= 0 return raw }')
        self.assertEqual((post['code'],post['violated']),('E012','ensures result >= 0'))
        own=error('fn main() -> Int { let x = 0 - 5 requires x >= 0 return x }')
        self.assertEqual((own['code'],own['violated']),('E011','requires x >= 0'))
        self.assertIn('default',own['hint'])

    def test_help(self):
        quick=sp.run([self.compiler,'help'],capture_output=True,text=True,check=True).stdout
        self.assertIn('APL agent quickstart',quick)
        self.assertLess(len(quick.split()),800)
        topics=sp.run([self.compiler,'help','topics'],capture_output=True,text=True,check=True).stdout
        self.assertIn('nominal integer domains',topics)
        records=sp.run([self.compiler,'help','records'],capture_output=True,text=True,check=True).stdout
        self.assertTrue(records.startswith('## Branches, records and lists'))
        self.assertIn('Transactional edits',sp.run([self.compiler,'help','edit'],capture_output=True,text=True).stdout)
        missing=sp.run([self.compiler,'help','nonsense'],capture_output=True,text=True)
        self.assertEqual(missing.returncode,2)

    def test_contract_edits(self):
        from tools.agent import edit
        src=Path('benchmarks/agent/fixtures/P06.apl').read_bytes()
        self.source.write_bytes(src)
        with self.assertRaisesRegex(ValueError,'E012'):
            edit(self.compiler,self.source,{'ensures':{'normalize':['result >= 0']}},True)
        self.assertEqual(self.source.read_bytes(),src)
        result=edit(self.compiler,self.source,{'returns':{'normalize':'max(raw, 0)'},'ensures':{'normalize':['result >= 0']},
                                               'requires':{'quote':['q <= I64_MAX']}},True)
        self.assertEqual((result['status'],result['symbols']),('applied',['normalize','quote']))
        new=self.source.read_text()
        self.assertIn('fn normalize(raw: Int) -> Int { ensures result >= 0 return max(raw, 0) }',new)
        self.assertIn('    requires q >= 0\n    requires q <= I64_MAX\n    return q / 2',new)
        whole='fn normalize(raw: Int) -> Int {\n    return if raw < 0 { 0 } else { raw }\n}'
        self.source.write_bytes(src)
        edit(self.compiler,self.source,{'functions':{'normalize':whole}},True)
        self.assertTrue(self.source.read_text().startswith(whole))
        for bad in [{'functions':{'normalize':'fn other(raw: Int) -> Int { return raw }'}},
                    {'ensures':{'normalize':[]}},{'returns':{}},{'revision':'x'},{'unknown':{}}]:
            before=self.source.read_bytes()
            with self.assertRaises(ValueError):
                edit(self.compiler,self.source,bad,True)
            self.assertEqual(self.source.read_bytes(),before)

    def test_audit_suggestions(self):
        from tools.agent import audit
        finding=audit(self.compiler,Path('examples/functions.apl').read_bytes(),'savings')
        self.assertTrue(finding['actionable'])
        best=finding['suggestions'][0]
        self.assertEqual(set(best['rejects']),{'0','1','pay'})
        self.assertIn('result <= pay',[s['ensures'] for s in finding['suggestions']])
        strong=audit(self.compiler,Path('examples/invoice.apl').read_bytes(),'due')
        self.assertNotIn('suggestions',strong)

    def test_nominal_domains(self):
        src=Path('examples/domains/contribution.apl').read_text()
        program=Parser(src).program()
        self.assertEqual(program.returns,'Cents')
        self.assertEqual(run(program),500)
        self.assertEqual(run(program,values=[50000,1250]),6250)
        card=self.query('deps',src,'contribution')
        self.assertEqual(card['parameters'],['Cents','BasisPoints'])
        self.assertEqual(card['returns'],'Cents')
        sp.run([self.compiler,'build',self.source,'-o',self.binary],check=True)
        self.assertEqual(sp.check_output([self.binary,'50000','1250']),b'6250\n')
        for old,new in [
                ('Cents(salary), BasisPoints(percentage)','BasisPoints(percentage), Cents(salary)'),
                ('pay >= Cents(0)','pay >= BasisPoints(0)'),
                ('return pay * Int(rate)','return pay * rate'),
                ('return pay * Int(rate) / 10000','return if pay == Cents(0) { pay } else { rate }'),
                ('return pay * Int(rate) / 10000','return rate'),
                ('Cents(salary)','Cents(BasisPoints(salary))'),
                ('Cents(salary)','salary')]:
            bad=src.replace(old,new)
            self.assertEqual(json.loads(self.emit(bad).stderr)['code'],'E033')
            with self.assertRaises(Error) as ctx:
                Parser(bad).program()
            self.assertEqual(ctx.exception.info['code'],'E033')

    def test_domain_boundaries(self):
        for body in ['let a = Cents(1) return a + Basis(1)',
                     'let a = [Cents(1)] return a[0]',
                     'let a = min(Cents(1), 1) return Int(a)',
                     'concurrent { let a = Cents(1) let b = Basis(2) } return Int(a + b)']:
            code='domain Cents domain Basis fn main() -> Int { '+body+' }'
            self.assertEqual(json.loads(self.emit(code).stderr)['code'],'E033')
        code='domain Cents fn main() -> Cents { return Cents(9223372036854775807) + Cents(1) }'
        self.source.write_text(code)
        self.assertEqual(json.loads(sp.run([self.compiler,'check',self.source],capture_output=True).stderr)['code'],'E008')
