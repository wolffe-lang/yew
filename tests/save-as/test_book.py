#!/usr/bin/env python3
"""Synthetic byte-contract controls, not native book-run records."""
import sys,unittest
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from book import compare,marked,BEGIN,END
C=b'# yew-macro: 1\n# recorded-with: yew 1.0.0-dev\n# events: 1\nmacro a = @[ l > ];\n'
P=C.replace(b'yew 1.0.0-dev',b'yew 0.1.0')
class Tests(unittest.TestCase):
    def test_exact_own_binary_version_only(self):
        self.assertTrue(compare(C,P,b'yew 0.1.0\nmodules: ...\n')['other_bytes_exact'])
    def test_wrong_but_plausible_version_rejected(self):
        with self.assertRaises(ValueError):compare(C,P.replace(b'0.1.0',b'0.2.0'),b'yew 0.1.0\n')
    def test_any_second_difference_rejected(self):
        for candidate in (P.replace(b'l >',b'l <'),P+b'\n',b' '+P,P.replace(b'# events: 1',b'# events: 2')):
            with self.assertRaises(ValueError):compare(C,candidate,b'yew 0.1.0\n')
    def test_missing_or_duplicate_line_rejected(self):
        for candidate in (P.replace(b'# recorded-with: yew 0.1.0\n',b''),P+b'# recorded-with: yew 0.1.0\n'):
            with self.assertRaises(ValueError):compare(C,candidate,b'yew 0.1.0\n')
    def test_invalid_binary_version_rejected(self):
        with self.assertRaises(ValueError):compare(C,P,b'other 0.1.0\n')
    def test_markers_must_be_unique(self):
        self.assertEqual(marked(BEGIN+C+END,BEGIN,END),C)
        with self.assertRaises(ValueError):marked(BEGIN+C+END+BEGIN,BEGIN,END)
if __name__=='__main__':unittest.main(verbosity=2)
