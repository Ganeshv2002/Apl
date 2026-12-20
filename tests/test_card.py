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
