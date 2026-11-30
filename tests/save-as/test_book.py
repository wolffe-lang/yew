#!/usr/bin/env python3
"""Synthetic byte-contract controls, not native book-run records.

The port's version is the manifest's, read through tools/check-version --print:
that row fails on a second copy of the number. The C sample's provenance names
a pre-release of another major, as C yew's own does, made from that number so
it is never the port's and is never written here."""
import re,subprocess,sys,unittest
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from book import compare,marked,BEGIN,END
VERSION=subprocess.run([sys.executable,'-I',str(HERE.parents[1]/'tools/check-version'),'--print'],capture_output=True,text=True,check=True).stdout.strip().encode()
if not re.fullmatch(rb'[0-9]+\.[0-9]+\.[0-9]+',VERSION):raise SystemExit('manifest version is not three numbers: %r'%VERSION)
def raised(field):
    parts=VERSION.split(b'.');parts[field]=str(int(parts[field])+1).encode();return b'yew '+b'.'.join(parts)
OWN=b'yew '+VERSION
THEIRS=raised(0)+b'-pre'
C=b'# yew-macro: 1\n# recorded-with: '+THEIRS+b'\n# events: 1\nmacro a = @[ l > ];\n'
P=C.replace(THEIRS,OWN)
class Tests(unittest.TestCase):
    def test_exact_own_binary_version_only(self):
        self.assertTrue(compare(C,P,OWN+b'\nmodules: ...\n')['other_bytes_exact'])
    def test_wrong_but_plausible_version_rejected(self):
        with self.assertRaises(ValueError):compare(C,P.replace(OWN,raised(1)),OWN+b'\n')
    def test_any_second_difference_rejected(self):
        for candidate in (P.replace(b'l >',b'l <'),P+b'\n',b' '+P,P.replace(b'# events: 1',b'# events: 2')):
            with self.assertRaises(ValueError):compare(C,candidate,OWN+b'\n')
    def test_missing_or_duplicate_line_rejected(self):
        line=b'# recorded-with: '+OWN+b'\n'
        for candidate in (P.replace(line,b''),P+line):
            with self.assertRaises(ValueError):compare(C,candidate,OWN+b'\n')
    def test_invalid_binary_version_rejected(self):
        with self.assertRaises(ValueError):compare(C,P,b'other '+VERSION+b'\n')
    def test_markers_must_be_unique(self):
        self.assertEqual(marked(BEGIN+C+END,BEGIN,END),C)
        with self.assertRaises(ValueError):marked(BEGIN+C+END+BEGIN,BEGIN,END)
if __name__=='__main__':unittest.main(verbosity=2)
