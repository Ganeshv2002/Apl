import subprocess
import sys
import unittest
from pathlib import Path


class Tour(unittest.TestCase):
    def test_read_only_tour(self):
        example = Path('examples/verification/ambiguous.apl')
        before = example.read_bytes()
        output = subprocess.check_output([sys.executable,'tools/demo.py'],text=True)
        self.assertIn('Both 41 and 43',output)
        self.assertIn('admits only 41',output)
        self.assertEqual(before,example.read_bytes())
