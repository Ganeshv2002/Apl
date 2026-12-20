import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from apl import native_driver
from tools import workflow


class Card(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = native_driver()

    def card(self, path, name, *flags):
        return subprocess.check_output([self.compiler, 'card', path, name, *map(str, flags)])

    def test_project_equivalence(self):
        for path, name in [(Path('examples/workflow/modules/main.apl'), 'pay_clamp'),
                           (Path('examples/functions.apl'), 'capped')]:
            src, locations = workflow.project.load(self.compiler, path)
            for level in range(5):
                original = workflow.context(self.compiler, src, name, level, 2048, locations[name])
                self.assertEqual(json.loads(self.card(path, name, level)), original)
            self.assertEqual(self.card(path, name), self.card(path, name, 2))

    def test_budget(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'é.apl'
            path.write_bytes(b'fn main() -> Int {\r\n\treturn 2\r\n}')
            full = self.card(path, 'main', 4)
            self.assertEqual(full, self.card(path, 'main', 4, len(full)))
            short = self.card(path, 'main', 4, len(full)-1)
            self.assertLess(len(short), len(full))
            self.assertIn('code', json.loads(short)['omitted'])
            for name, level, size in [('missing', 0, 500), ('main', 5, 500), ('main', 4, 1)]:
                p = subprocess.run([self.compiler, 'card', path, name, str(level), str(size)],
                                   capture_output=True)
                self.assertEqual(p.returncode, 1)
                self.assertIn('code', json.loads(p.stderr))

    def test_single_pass_import_checks(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            entry = root/'main.apl'
            entry.write_text('import a\nfn main() -> Int { return a_f() }')
            a, b = root/'a.aplm', root/'b.aplm'
            b.write_text('fn b_f() -> Int { return 1 }')
            a.write_text('import b\nfn a_f() -> Int { return b_f() }')
            self.assertEqual(json.loads(self.card(entry, 'b_f'))['module'], 'b')
            entry.write_text('import a\nfn main() -> Int { return b_f() }')
            for module, error in [
                (a.read_text(), 'Missing direct import'),
                ('import b\nimport b', 'Duplicate import'),
                ('import a', 'Import cycle'),
                ('import b\nfn wrong() -> Int { return 1 }', 'prefix'),
                ('fn main() -> Int { return 1 }', 'Unexpected token'),
            ]:
                a.write_text(module)
                proc = subprocess.run([self.compiler, 'card', entry, 'main', '0'], capture_output=True)
                self.assertEqual(proc.returncode, 1)
                self.assertIn(error, json.loads(proc.stderr)['message'])
            a.write_text('fn a_f() -> Int { return')
            entry.write_text('import a\n1 } fn main() -> Int { return 0 }')
            proc = subprocess.run([self.compiler, 'card', entry, 'main'], capture_output=True)
            self.assertIn(b'boundary', proc.stderr)

    def test_implementation_revision_and_graph(self):
        from tools.agent import edit, revision
        path = Path('examples/functions.apl')
        compact = json.loads(self.card(path, 'savings', 'impl'))
        full = json.loads(self.card(path, 'savings', 4))
        self.assertEqual(compact['code'], full['code'])
        self.assertEqual(compact['recheck'], full['recheck'])
        self.assertEqual(compact['revision'], revision(path.read_bytes()))
        with tempfile.TemporaryDirectory() as d:
            copy = Path(d)/'main.apl'
            copy.write_bytes(path.read_bytes())
            patch = dict(returns={'savings': 'pay / 21'}, revision=compact['revision'])
            edit(self.compiler, copy, patch)
            copy.write_bytes(copy.read_bytes()+b'\n')
            with self.assertRaisesRegex(ValueError, 'Stale revision'):
                edit(self.compiler, copy, patch)

    def test_module_implementation(self):
        path = Path('examples/workflow/modules/main.apl')
        raw = self.card(path, 'pay_clamp', 'impl')
        compact = json.loads(raw)
        full = json.loads(self.card(path, 'pay_clamp', 4))
        self.assertNotIn('revision', compact)
        self.assertEqual(compact['project_revision'], full['revision'])
        for key in ('file', 'line', 'module', 'context', 'code'):
            self.assertEqual(compact[key], full[key])
        proc = subprocess.run([self.compiler, 'card', path, 'pay_clamp', 'impl', str(len(raw)-1)],
                              capture_output=True)
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(proc.stdout)

    def test_cli_forwarding(self):
        import sys
        path = Path('examples/functions.apl')
        cmd = [sys.executable, 'tools/workflow.py', '--compiler', self.compiler,
               'context', path, 'savings']
        self.assertEqual(subprocess.check_output(cmd), self.card(path, 'savings'))
        self.assertEqual(subprocess.check_output(cmd+['--implementation']),
                         self.card(path, 'savings', 'impl'))
        failed = subprocess.run(cmd+['--bytes', '1'], capture_output=True)
        self.assertEqual(failed.returncode, 1)
        self.assertEqual(json.loads(failed.stderr)['status'], 'failed')
        self.assertFalse(failed.stdout)
