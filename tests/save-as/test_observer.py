#!/usr/bin/env python3
"""Verdict controls only; fixtures are synthetic states, not native-run claims."""
import copy,json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from check import validate,plant_exact,Contract,OWNER_ERROR
import observe
MANIFEST=json.loads((HERE/'manifest.json').read_text())
FIX=json.loads((HERE/'verdict-fixtures.json').read_text())['cases']
ROOT=Path('/fixture')

def verdict(name,data=None):return validate(copy.deepcopy(FIX[name]) if data is None else data,next(c for c in MANIFEST if c['name']==name),ROOT)
def planted():
    rows=[]
    for c in MANIFEST:
        d=copy.deepcopy(FIX[c['name']])
        if c['operation'].startswith('commit-new-name'):
            d['alive_after_first']=False;d['cleanup'].update(clean=False,wait_status=1024);d['editor_log']=OWNER_ERROR
        rows.append({'name':c['name'],'verdict':verdict(c['name'],d)})
    return rows
class Tests(unittest.TestCase):
    def test_cold_start_waits_for_a_real_fixture_frame(self):
        class VT:
            ready=False
            def rows(self):
                rows=['']*24
                if self.ready:rows[1]='foo.bar  baz';rows[23]=' L '
                return rows
        vt=VT()
        class Session:
            pumps=0
            def pump(self,seconds):
                self.pumps+=1
                if self.pumps==2:vt.ready=True
            def alive(self):return True
        s=Session();frames=[];observe.wait_fixture(s,vt,frames.append)
        self.assertEqual(s.pumps,2);self.assertEqual(len(frames),2)
    def test_startup_timeout_is_not_a_semantic_pass(self):
        class VT:
            def rows(self):return ['']*24
        class Session:
            def pump(self,seconds):pass
            def alive(self):return True
        with patch.object(observe.time,'monotonic',side_effect=[0,0,20]):
            with self.assertRaisesRegex(AssertionError,'deadline'):observe.wait_fixture(Session(),VT(),lambda label:None)
    def test_all_nine_intents(self):
        for c in MANIFEST:self.assertEqual(verdict(c['name'])['kind'],'pass',c['name'])
    def test_complete_copy_but_dead_editor_is_red(self):
        d=copy.deepcopy(FIX['save-as-clean']);d['alive_after_first']=False;d['cleanup'].update(clean=False,wait_status=1024);d['editor_log']=OWNER_ERROR
        self.assertEqual(verdict('save-as-clean',d),{'kind':'fail','reason':'snapshot-owner-after-commit'})
    def test_original_or_active_name_or_copy_corruption(self):
        for field in ('original_hex','continued_copy_hex'):
            d=copy.deepcopy(FIX['save-as-clean']);d[field]=b'wrong'.hex();self.assertEqual(verdict('save-as-clean',d)['kind'],'fail')
        d=copy.deepcopy(FIX['save-as-clean']);d['observations']['after-first']['path']='/fixture/fixture.txt';self.assertEqual(verdict('save-as-clean',d)['kind'],'fail')
    def test_other_unsaved_text_and_dirty_are_both_required(self):
        for change in ('text','dirty','disk'):
            d=copy.deepcopy(FIX['save-as-second-unsaved'])
            if change=='text':d['observations']['other-after']['hex']=b'other buffer\n'.hex()
            elif change=='dirty':d['observations']['other-after']['frame_rows'][0]='other.txt'
            else:d['other_disk_hex']=b'OTHER_UNSAVEDother buffer\n'.hex()
            self.assertEqual(verdict('save-as-second-unsaved',d)['kind'],'fail')
    def test_refusal_text_rollback_and_absence(self):
        for change in ('error','name','text','copy'):
            d=copy.deepcopy(FIX['save-as-readonly-destination'])
            if change=='error':d['first_write_rows']=['E: ignored']
            elif change=='name':d['observations']['after-first']['path']='/fixture/copy.txt'
            elif change=='text':d['observations']['after-first']['hex']=b'wrong'.hex()
            else:d['copy_hex']=b'created'.hex()
            self.assertEqual(verdict('save-as-readonly-destination',d)['kind'],'fail')
    def test_new_baseline_local_and_external_bytes(self):
        for change in ('baseline','external','local','error'):
            d=copy.deepcopy(FIX['save-as-external-change-new-path'])
            if change=='baseline':d['alive_after_baseline_save']=False
            elif change=='external':d['copy_hex']=d['observations']['after-external-error']['hex']
            elif change=='local':d['observations']['after-external-error']['hex']=b'EXTERNAL\n'.hex()
            else:d['external_error_rows']=['E: wrong']
            self.assertEqual(verdict('save-as-external-change-new-path',d)['kind'],'fail')
    def test_macro_store_and_explicit_export_are_distinct(self):
        for field in ('continued_copy_hex','explicit_macro_copy_hex'):
            d=copy.deepcopy(FIX['save-as-macro-buffer']);d[field]=b'wrong'.hex();self.assertEqual(verdict('save-as-macro-buffer',d)['kind'],'fail')
    def test_exact_plant_set_derived_from_operations(self):
        line,names=plant_exact(planted(),MANIFEST);self.assertEqual(line,'PLANT-SET exact expected=6 observed=6 missing=0 unexpected=0');self.assertNotIn('save-as-readonly-destination',names)
    def test_exactness_rejects_missing_extra_duplicate_wrong_reason_and_setup(self):
        for change in ('missing','extra','duplicate','reason','setup','green'):
            rows=planted()
            if change=='missing':rows.pop()
            elif change=='extra':rows.append(copy.deepcopy(rows[0]))
            elif change=='duplicate':rows[-1]=copy.deepcopy(rows[0])
            elif change=='reason':rows[0]['verdict']['reason']='other-editor-exit-after-write'
            elif change=='setup':rows[0]['verdict']={'kind':'infra','reason':'compiler/setup'}
            else:rows[0]['verdict']={'kind':'pass','reason':'wrongly-green'}
            with self.assertRaises(Contract):plant_exact(rows,MANIFEST)
    def test_setup_is_not_semantic_red(self):
        d=copy.deepcopy(FIX['save-as-clean']);d['body_error']='fake setup error';self.assertEqual(verdict('save-as-clean',d)['kind'],'infra')
if __name__=='__main__':unittest.main(verbosity=2)
