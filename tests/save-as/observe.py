#!/usr/bin/env python3
"""Real-key Save-As observations, kept separate from their semantic verdict."""
from pathlib import Path
import hashlib,importlib.util,json,os,re,runpy,sys,time,traceback
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2]
QUIT=b'\x1b[15;5~'

def require_recording(rows):assert 'recording @a' in rows[23] and 'REC' in rows[23],'named register did not start recording'

def require_macro_buffer(rows):assert '*macro a*' in rows[0] and any('# yew-macro: 1' in line for line in rows),'not a macro source buffer'

def direct_quit(s,sync):
 """Use the injected explicit quit_force binding, never :w/:q or a rename. The editor may sync
 files as it quits, so its exit is waited for up to ANSWER_BOUND seconds."""
 error=None
 try:
  if s.alive():s.send(b'\x1b');s.send(QUIT)
  end=time.monotonic()+ANSWER_BOUND
  while s.alive() and time.monotonic()<end:s.pump(.05)
  s.pump(.1);sync('quit-drained')
 except BaseException:error=traceback.format_exc()
 gone=not s.alive();before_hangup=gone
 try:os.close(s.fd)
 except OSError:pass
 if not gone:
  end=time.monotonic()+2
  while s.alive() and time.monotonic()<end:time.sleep(.02)
 return {'clean':before_hangup and s.status==0 and error is None,'wait_status':s.status,'exit_before_hangup':before_hangup,'error':error}

support=SimpleNamespace(require_recording=require_recording,require_macro_buffer=require_macro_buffer,direct_quit=direct_quit)

def api():
 spec=importlib.util.spec_from_file_location("saveas_vt",ROOT/"tests/selection/terminal.py")
 terminal=importlib.util.module_from_spec(spec);spec.loader.exec_module(terminal)
 return SimpleNamespace(terminal=terminal,editing=runpy.run_path(str(ROOT/"tools/editing-row"),run_name="editing_observer"),SEED=b"foo.bar  baz\n",ESC=b"\x1b")

ANSWER_BOUND=10

def wait_answer(s,sync,label,key,f):
 """Send a read-only query key and wait for its answer file, at most ANSWER_BOUND seconds. The
 editor writes the answer with a sync, which a busy disk can hold for seconds."""
 s.send(key);end=time.monotonic()+ANSWER_BOUND
 while not f.exists() and time.monotonic()<end:
  assert s.alive(),'editor exited before answering'
  s.pump(.05)
 s.pump(.05);sync(label);return f.exists()

def settle(s,since,quiet=.1):
 """Wait, at most ANSWER_BOUND seconds, until the editor has drawn past `since` (a length of its
 output) and then gone quiet for `quiet` seconds, or has exited; a synced write can hold it for
 seconds."""
 end=time.monotonic()+ANSWER_BOUND
 while len(s.raw)<=since and time.monotonic()<end and s.alive():
  s.pump(.05)
 while len(s.raw)>since and time.monotonic()<end:
  last=len(s.raw);s.pump(quiet)
  if len(s.raw)==last:break

def leave_prompt(s,vt,sync,label,esc):
 """Close a prompt with at most three Escapes, each sent only after the editor drew the last."""
 for n in range(3):
  if vt.rows()[23].startswith(' L '):return
  assert s.alive(),'editor exited while cancelling the prompt'
  since=len(s.raw);s.send(esc);settle(s,since);sync(label+'-escape-'+str(n+1))
 assert vt.rows()[23].startswith(' L '),'C/port modal cancellation did not return to L'

def wait_screen(s,vt,sync,label,cond):
 """Pump, at most ANSWER_BOUND seconds, until cond(vt.rows()) holds, syncing on each drawing."""
 end=time.monotonic()+ANSWER_BOUND;n=-1
 while True:
  if len(s.raw)!=n:
   n=len(s.raw);sync(label)
   if cond(vt.rows()):return True
  if time.monotonic()>=end or not s.alive():return False
  s.pump(.05)

def key_until(s,vt,sync,label,key,cond):
 """Send one key and wait, at most ANSWER_BOUND seconds, for the screen it should bring."""
 s.send(key);return wait_screen(s,vt,sync,label,cond)

def holds(check):
 """A screen check that asserts, as a predicate."""
 def f(rows):
  try:check(rows)
  except AssertionError:return False
  return True
 return f

def run_command(s,vt,sync,label,text,prompt,esc):
 """Open the command line, then send `text` and its Enter in one write, as the session's own
 `ex` does, and wait for the editor to draw again or exit. The editor handles every key a read
 brings before it draws, and draws only after the command, its synced writes included, is done
 (draw_order.py), so what the row reads next is the command's result."""
 s.send(esc);mark=len(s.raw);s.send(b':')
 if not wait_screen(s,vt,sync,label+'-prompt',lambda rows:prompt.search(s.raw,mark) is not None):return False
 since=len(s.raw);s.send(text.encode()+b'\r');settle(s,since);sync(label);return True

def wait_fixture(s,vt,sync,timeout=10,needle='foo.bar  baz'):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  s.pump(.1);sync('startup-wait')
  if any(needle in line for line in vt.rows()) and vt.rows()[23].startswith(' L '):return
  assert s.alive(),'editor exited before the fixture frame'
 raise AssertionError('fixture frame deadline exceeded')

def row(r,item,kind,root):
 root.mkdir()
 for n in ('home','config','state','cache','tmp'):(root/n).mkdir()
 original=root/'fixture.txt';original.write_bytes(r.SEED);other=root/'other.txt';other.write_bytes(b'other buffer\n');copy=root/'copy.txt';dumpfile=root/'dump.bin';pathfile=root/'dump.path'
 readonly=None
 if kind=='save-as-overwrite-existing':copy.write_bytes(b'EXISTING DESTINATION\n')
 if kind=='save-as-readonly-destination':
  readonly=root/'readonly';readonly.mkdir();readonly.chmod(0o555);copy=readonly/'copy.txt'
  try:(readonly/'permission-probe').write_bytes(b'probe')
  except PermissionError:pass
  else:
   readonly.chmod(0o700);raise RuntimeError('read-only directory ineffective for this uid; setup error, not a semantic result')
 if kind=='save-as-refused-path':copy=root/'missing-parent/copy.txt'
 data_script='import buf; import span; import io; io.write('+json.dumps(str(dumpfile))+', span.text(buf.span(buf.current(), 0, buf.len(buf.current()))));'
 path_script='import buf; import io; io.write('+json.dumps(str(pathfile))+', buf.path(buf.current()));'
 bindings=[]
 for key,cmd,arg in [('5','ed.quit_force',None),('6','ed.fl.eval',data_script),('2','ed.fl.eval',path_script),('3','ed.buf.open',str(original)),('4','ed.buf.open',str(other)),('8','ed.buf.open',str(copy)),('7','ed.macro.edit','a'),('10','ed.macro.record','a'),('9','ed.macro.stop',None),('12','ed.move.unit.next',None)]:
  bindings.append('bind("L", "C-<f'+key+'>", '+json.dumps(cmd)+('' if arg is None else ', {sarg: '+json.dumps(arg)+'}')+')')
 cfg=root/'config/yew';cfg.mkdir();(cfg/'init.fl').write_text('\n'.join(bindings)+'\n')
 env={'PATH':'/usr/bin:/bin','HOME':str(root/'home'),'XDG_CONFIG_HOME':str(root/'config'),'XDG_STATE_HOME':str(root/'state'),'XDG_CACHE_HOME':str(root/'cache'),'TMPDIR':str(root/'tmp'),'SHELL':'/bin/sh','TERM':item.get('term','xterm-256color'),'LANG':'C.UTF-8','YEW_COLORS':'256','YEW_RUNTIME_DIR':str(item['runtime']),'YEW_LOG':str(root/'editor.log'),'YEW_CLIPBOARD':'none','YEW_OSC52':'off','ROW_SUFFIX':'txt'}
 frames=[];vt=r.terminal.VT();seen=0;s=None;result={'editor':item['tag'],'case':kind,'body_error':None,'observations':{}}
 with (root/'pty.raw').open('wb') as raw:
  def sync(label):
   nonlocal seen
   vt.feed(bytes(s.raw[seen:]));seen=len(s.raw);frames.append({'label':label,'rows':vt.rows(),'cursor':[vt.y,vt.x]})
  def take(label,data=None):
   if data is not None:s.send(data)
   s.pump(.3);sync(label)
  def dump(label,path=True):
   for p in (dumpfile,pathfile):
    if p.exists():p.unlink()
   assert wait_answer(s,sync,label+'-read-text',b'\x1b[17;5~',dumpfile),'read-only text API failed'
   data={'hex':dumpfile.read_bytes().hex(),'frame_rows':vt.rows()}
   if path:
    assert wait_answer(s,sync,label+'-read-path',b'\x1b[1;5Q',pathfile),'read-only path API failed';data['path']=pathfile.read_text()
   result['observations'][label]=data;return bytes.fromhex(data['hex'])
  def command(label,text):
   assert run_command(s,vt,sync,label,text,r.editing['CMDLINE'],r.ESC),'command input not delivered';return s.alive()
  def document_mode(label):leave_prompt(s,vt,sync,label,r.ESC)
  try:
   s=r.editing['Session'](str(item['binary']),str(root),env,raw);wait_fixture(s,vt,sync)
   if kind=='save-as-second-unsaved':
    assert key_until(s,vt,sync,'open-other',b'\x1b[1;5S',lambda rows:'other.txt' in rows[23]),'other buffer not opened'
    take('dirty-other',b'iOTHER_UNSAVED');take('leave-other-insert',r.ESC);assert dump('other-before')==b'OTHER_UNSAVEDother buffer\n';take('return-original',b'\x1b[1;5R')
   if kind in ('save-as-modified','save-as-readonly-destination','save-as-external-change-new-path'):
    take('dirty-original',b'iUNSAVED');take('leave-insert',r.ESC)
   if kind=='save-as-macro-buffer':
    key_until(s,vt,sync,'record',b'\x1b[21;5~',holds(support.require_recording));support.require_recording(vt.rows());take('motion',b'\x1b[24;5~')
    assert key_until(s,vt,sync,'stop',b'\x1b[20;5~',lambda rows:'recorded @a (1 events,' in rows[23]),'macro recording did not stop'
    key_until(s,vt,sync,'macro-edit',b'\x1b[18;5~',holds(support.require_macro_buffer));support.require_macro_buffer(vt.rows())
   before=dump('before',kind!='save-as-macro-buffer');result['before_text_hex']=before.hex()
   target=original if kind=='save-current-path' else copy
   argument=str(target.relative_to(root)) if kind in ('save-as-readonly-destination','save-as-refused-path') else str(target)
   result['alive_after_first']=command('after-first-write','w' if kind=='save-current-path' else 'w '+argument)
   result['first_write_rows']=vt.rows();result['first_copy_hex']=target.read_bytes().hex() if target.exists() else None
   if result['alive_after_first']:
    document_mode('after-first');dump('after-first')
    committed=target.exists() and target.read_bytes()==before;result['copy_matches_before']=committed
    if committed and kind not in ('save-current-path','save-as-readonly-destination','save-as-refused-path'):
     if kind=='save-as-second-unsaved':
      take('revisit-other',b'\x1b[1;5S');dump('other-after');take('return-copy',b'\x1b[19;5~')
     if kind=='save-as-external-change-new-path':
      take('new-file-first-home',b'gg');take('new-file-first-edit',b'iFIRST');take('new-file-first-escape',r.ESC)
      result['alive_after_baseline_save']=command('save-new-baseline','w');result['baseline_copy_hex']=copy.read_bytes().hex()
      if s.alive():
       document_mode('baseline');dump('new-baseline')
       take('new-file-second-home',b'gg');take('new-file-second-edit',b'iSECOND');take('new-file-second-escape',r.ESC);dump('before-external-mutation');copy.write_bytes(b'EXTERNAL\n')
       result['alive_after_external_check']=command('external-change-check','w');result['external_error_rows']=vt.rows();result['external_disk_hex']=copy.read_bytes().hex()
       if s.alive():document_mode('external-error');dump('after-external-error')
     else:
      take('continued-home',b'G' if kind=='save-as-macro-buffer' else b'gg');take('continued-edit',b'i#CONTINUED\r' if kind=='save-as-macro-buffer' else b'iZ');take('continued-escape',r.ESC);dump('continued-before-save')
      result['alive_after_continued_save']=command('continued-save','w');result['continued_copy_hex']=copy.read_bytes().hex()
      if s.alive():
       document_mode('continued');dump('after-continued-save')
       if kind=='save-as-macro-buffer':
        result['alive_after_explicit_macro_export']=command('continued-explicit-macro-export','w '+str(copy));result['explicit_macro_copy_hex']=copy.read_bytes().hex()
        if s.alive():document_mode('explicit-macro');dump('after-explicit-macro-export')
  except BaseException:result['body_error']=traceback.format_exc()
  finally:
   if s is not None:result['cleanup']=support.direct_quit(s,sync)
   else:result['cleanup']={'clean':False,'wait_status':None}
   if readonly is not None:readonly.chmod(0o700)
   result.update(original_hex=original.read_bytes().hex(),other_disk_hex=other.read_bytes().hex(),copy_hex=copy.read_bytes().hex() if copy.exists() else None)
   (root/'frames.json').write_text(json.dumps(frames,indent=2)+'\n');(root/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
 return result
