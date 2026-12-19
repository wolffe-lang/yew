#!/usr/bin/env python3
"""Verdict controls only; fixtures are synthetic states, not native-run claims."""
import copy,json,re,sys,tempfile,unittest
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
    def test_a_late_answer_is_waited_for(self):
        # A read-only answer is written to disk with a sync, which a busy disk can hold for
        # seconds; a fixed short wait read such an answer as a broken query API.
        class Session:
            sent=b'';pumps=0
            def send(self,data):self.sent+=data
            def pump(self,seconds):
                self.pumps+=1
                if self.pumps==40:answer.write_text('late')
            def alive(self):return True
        with tempfile.TemporaryDirectory() as d:
            answer=Path(d)/'dump.path';s=Session();labels=[]
            self.assertTrue(observe.wait_answer(s,labels.append,'x-read-path',b'\x1b[1;5Q',answer))
            self.assertEqual(s.sent,b'\x1b[1;5Q');self.assertEqual(s.pumps,41);self.assertEqual(labels,['x-read-path'])
    def test_an_answer_that_never_comes_is_bounded(self):
        class Session:
            def send(self,data):pass
            def pump(self,seconds):pass
            def alive(self):return True
        with tempfile.TemporaryDirectory() as d:
            with patch.object(observe.time,'monotonic',side_effect=[0,1,observe.ANSWER_BOUND+1]):
                self.assertFalse(observe.wait_answer(Session(),lambda label:None,'x-read-text',b'k',Path(d)/'dump.bin'))
    def test_an_editor_that_exits_before_answering_is_not_waited_for(self):
        class Session:
            def send(self,data):pass
            def pump(self,seconds):raise AssertionError('pumped a dead editor')
            def alive(self):return False
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(AssertionError,'exited before answering'):
                observe.wait_answer(Session(),lambda label:None,'x-read-text',b'k',Path(d)/'dump.bin')
    def prompt(self,draws):
        """A VT and a session whose prompt closes on the Escape numbered in `draws`; each Escape is
        drawn only after `delay` pumps (a synced write holding the editor)."""
        class VT:
            mode=':'
            def rows(self):return ['']*23+[' L ' if self.mode=='L' else ':w copy.txt']
        vt=VT()
        class Session:
            raw=bytearray();escapes=0;pumps=0;delay=0;due=None
            def send(self,data):
                assert data==b'\x1b';self.escapes+=1;self.due=self.pumps+self.delay
            def pump(self,seconds):
                self.pumps+=1
                if self.due is not None and self.pumps>=self.due:
                    self.due=None;self.raw+=b'drawn'
                    if self.escapes==draws:vt.mode='L'
            def alive(self):return True
        return vt,Session()
    def test_a_slow_escape_is_waited_for_before_another_is_sent(self):
        vt,s=self.prompt(1);s.delay=40;labels=[]
        observe.leave_prompt(s,vt,labels.append,'after-first',b'\x1b')
        self.assertEqual(s.escapes,1);self.assertEqual(vt.mode,'L');self.assertEqual(labels,['after-first-escape-1'])
    def test_a_prompt_that_needs_two_escapes_gets_two(self):
        vt,s=self.prompt(2);s.delay=1
        observe.leave_prompt(s,vt,lambda label:None,'after-first',b'\x1b')
        self.assertEqual(s.escapes,2);self.assertEqual(vt.mode,'L');self.assertLess(s.pumps,20)
    def test_a_prompt_that_never_closes_fails_at_the_bound(self):
        vt,s=self.prompt(1);s.delay=10**9
        with patch.object(observe,'ANSWER_BOUND',0.05):
            with self.assertRaisesRegex(AssertionError,'did not return to L'):
                observe.leave_prompt(s,vt,lambda label:None,'after-first',b'\x1b')
        self.assertEqual(s.escapes,3)
    def command_session(self,enter_after,exits=False):
        """A session whose prompt draws at once and whose command line, sent with its Enter in one
        write as a user's typeahead is, is drawn only after `enter_after` pumps (a write held in
        its syncs); `done` is set when it draws."""
        class VT:
            row=''
            def rows(self):return ['']*23+[self.row]
        vt=VT()
        class Session:
            raw=bytearray();pumps=0;pending=[];done=False;dead=False
            def send(self,data):
                self.pending.append((data,self.pumps+(enter_after if data.endswith(b'\r') else 1)))
            def pump(self,seconds):
                self.pumps+=1
                for item in list(self.pending):
                    data,due=item
                    if self.pumps<due:continue
                    self.pending.remove(item)
                    if data==b':':self.raw+=b'\x1b[24;1H:';vt.row=':'
                    elif data.endswith(b'\r'):
                        if exits:self.dead=True
                        else:self.raw+=b'drawn';self.done=True;vt.row=' L  fixture.txt'
            def alive(self):return not self.dead
        return vt,Session()
    def test_a_command_is_awaited_until_the_editor_draws_after_enter(self):
        vt,s=self.command_session(40)
        self.assertTrue(observe.run_command(s,vt,lambda label:None,'after-first-write','w copy.txt',re.compile(rb'\x1b\[24;1H:'),b'\x1b'))
        self.assertTrue(s.done)
    def test_a_command_that_ends_the_editor_is_not_waited_out(self):
        vt,s=self.command_session(1,exits=True)
        self.assertTrue(observe.run_command(s,vt,lambda label:None,'after-first-write','w copy.txt',re.compile(rb'\x1b\[24;1H:'),b'\x1b'))
        self.assertFalse(s.alive());self.assertLess(s.pumps,20)
    def test_a_command_prompt_that_never_opens_is_not_delivered(self):
        class VT:
            def rows(self):return ['']*24
        class Session:
            raw=bytearray()
            def send(self,data):pass
            def pump(self,seconds):pass
            def alive(self):return True
        with patch.object(observe,'ANSWER_BOUND',0.05):
            self.assertFalse(observe.run_command(Session(),VT(),lambda label:None,'x','w',re.compile(rb'\x1b\[24;1H:'),b'\x1b'))
    def quit_session(self,exits_at):
        """A session on a fake clock that exits `exits_at` seconds after the quit key."""
        clock=[0.0]
        class Session:
            fd=-1;status=None;raw=bytearray()
            def send(self,data):pass
            def pump(self,seconds):
                clock[0]+=seconds
                if exits_at is not None and clock[0]>=exits_at:self.status=0
            def alive(self):return self.status is None
        def now():clock[0]+=0.001;return clock[0]
        def sleep(t):clock[0]+=t
        return clock,Session(),now,sleep
    def test_a_slow_quit_is_waited_for(self):
        clock,s,now,sleep=self.quit_session(5)
        with patch.object(observe.time,'monotonic',side_effect=now),patch.object(observe.time,'sleep',side_effect=sleep):
            r=observe.direct_quit(s,lambda label:None)
        self.assertTrue(r['clean'],r);self.assertTrue(r['exit_before_hangup'])
    def test_a_quit_that_never_ends_is_unclean_after_the_bound(self):
        clock,s,now,sleep=self.quit_session(None)
        with patch.object(observe.time,'monotonic',side_effect=now),patch.object(observe.time,'sleep',side_effect=sleep):
            r=observe.direct_quit(s,lambda label:None)
        self.assertFalse(r['clean']);self.assertFalse(r['exit_before_hangup']);self.assertGreaterEqual(clock[0],observe.ANSWER_BOUND)
    def screen_session(self,shows_after):
        """A session whose screen shows 'other.txt' only `shows_after` pumps after its key."""
        class VT:
            row=''
            def rows(self):return ['']*23+[self.row]
        vt=VT()
        class Session:
            raw=bytearray();pumps=0;due=None;keys=[]
            def send(self,data):self.keys.append(data);self.due=self.pumps+shows_after
            def pump(self,seconds):
                self.pumps+=1
                if self.due is not None and self.pumps>=self.due:self.raw+=b'drawn';vt.row=' L  other.txt'
            def alive(self):return True
        return vt,Session()
    def test_a_slow_screen_after_a_key_is_waited_for(self):
        vt,s=self.screen_session(40)
        self.assertTrue(observe.key_until(s,vt,lambda label:None,'open-other',b'\x1b[1;5S',lambda rows:'other.txt' in rows[23]))
        self.assertEqual(s.keys,[b'\x1b[1;5S'])
    def test_a_screen_that_never_comes_fails_at_the_bound(self):
        vt,s=self.screen_session(10**9)
        with patch.object(observe,'ANSWER_BOUND',0.05):
            self.assertFalse(observe.key_until(s,vt,lambda label:None,'open-other',b'\x1b[1;5S',lambda rows:'other.txt' in rows[23]))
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
