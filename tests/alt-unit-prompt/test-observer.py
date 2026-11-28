#!/usr/bin/env python3
"""Negative controls for the prompt-motion observer, not editor evidence."""
from pathlib import Path
import copy
import importlib.util
import unittest

spec=importlib.util.spec_from_file_location('prompt_contract',Path(__file__).with_name('run.py'))
row=importlib.util.module_from_spec(spec);spec.loader.exec_module(row)

class Observer(unittest.TestCase):
    def frame(self):
        return {'mode':'H','caret':[0,0],'document':'foo.bar  baz','styles':[['selected'],['selected'],['plain']]}

    def test_accepts_exact_frame_and_saved_bytes(self):
        f=self.frame();self.assertTrue(row.contract_ok(f,row.EXPECTED,'H',copy.deepcopy(f)))

    def test_rejects_wrong_caret(self):
        f=self.frame();f['caret']=[0,3];self.assertFalse(row.contract_ok(f,row.EXPECTED,'H'))

    def test_rejects_unclosed_prompt_or_wrong_return_mode(self):
        for mode in ('E-or-overlay','W','L'):
            f=self.frame();f['mode']=mode;self.assertFalse(row.contract_ok(f,row.EXPECTED,'H'))

    def test_rejects_wrong_selection_with_right_caret(self):
        f=self.frame();c=copy.deepcopy(f);c['styles'][0]=['plain']
        self.assertFalse(row.contract_ok(f,row.EXPECTED,'H',c))

    def test_rejects_wrong_document_or_saved_file(self):
        f=self.frame();self.assertFalse(row.contract_ok(f,b'fooX.bar  baz\n','H'))
        f['document']='wrong';self.assertFalse(row.contract_ok(f,row.EXPECTED,'H'))

    def test_general_end_target_and_unbound_control(self):
        f=self.frame();f['caret']=[0,7]
        saved=row.SEED[:7]+b'X'+row.SEED[7:]
        self.assertTrue(row.contract_ok(f,saved,'H',target=7))
        self.assertFalse(row.contract_ok(f,row.EXPECTED,'H',target=7))
        f['messages']=['unbound: C-<f12>']
        self.assertFalse(row.contract_ok(f,saved,'H',target=7))

if __name__=='__main__':unittest.main()
