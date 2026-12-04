#!/usr/bin/env python3
"""Literal alternate-unit prompt contract, paired with the delivered-key control.

Run independently over the pinned C editor and port. Exit1 is a measured
contract mismatch; exit2 is infrastructure, never a semantic red. ASCII only.
The saved X witness independently pins the final document insertion point.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[2]
editing = runpy.run_path(str(ROOT/'tools/editing-row'),run_name='editing_observer')
spec=importlib.util.spec_from_file_location('prompt_vt',ROOT/'tests/selection/terminal.py')
terminal=importlib.util.module_from_spec(spec);spec.loader.exec_module(terminal)
SEED=b'foo.bar  baz\n'
EXPECTED=b'Xfoo.bar  baz\n'
ESC=b'\x1b'
RIGHT=b'\x1b[C'
ALT_LEFT=b'\x1b[1;3D'


class Infra(Exception):
    pass


def snapshot(vt,y,x):
    cells=[vt.cells.get((y,x+i),(' ',(('default',),('default',),())) ) for i in range(len(SEED)-1)]
    footer=vt.rows()[23]
    mode='H' if footer.startswith(' H·') else ('W' if footer.startswith(' W ') else ('L' if footer.startswith(' L ') else 'E-or-overlay'))
    return {'caret':[vt.y-y,vt.x-x],'mode':mode,'footer':footer.rstrip(),
            'messages':[r.rstrip() for r in vt.rows()[-3:]],
            'document':''.join(c[0] for c in cells),
            'reverse_cells':[i for i,c in enumerate(cells) if 7 in c[1][2]],
            'styles':[c[1] for c in cells]}


def contract_ok(after,saved,mode,control=None,target=0):
    expected=SEED[:target]+b'X'+SEED[target:]
    return (after['mode']==mode and after['caret']==[0,target] and
            not any('unbound' in s.lower() for s in after.get('messages',[])) and
            after['document']==SEED.decode().rstrip('\n') and saved==expected and
            (control is None or after['styles']==control['styles']))


def row(binary,runtime,out,mode,via,command='move.unit.home_alt',wire=ALT_LEFT,target=0,bind=False):
    out.mkdir(parents=True,exist_ok=False)
    for name in ('home','config','state','cache','tmp'):(out/name).mkdir()
    if bind:
        cfg=out/'config/yew';cfg.mkdir()
        (cfg/'init.fl').write_text('bind("W", "C-<f12>", "ed.'+command+'")\n'+'bind("H", "C-<f12>", "ed.'+command+'")\n')
    fixture=out/'fixture.txt';fixture.write_bytes(SEED)
    env={'PATH':'/usr/bin:/bin','HOME':str(out/'home'),'XDG_CONFIG_HOME':str(out/'config'),
         'XDG_STATE_HOME':str(out/'state'),'XDG_CACHE_HOME':str(out/'cache'),'TMPDIR':str(out/'tmp'),
         'SHELL':'/bin/sh','TERM':'xterm-256color','LANG':'C.UTF-8','YEW_COLORS':'256',
         'YEW_RUNTIME_DIR':str(runtime),'YEW_LOG':str(out/'yew.log'),
         'YEW_CLIPBOARD':'none','YEW_OSC52':'off','ROW_SUFFIX':'txt'}
    vt=terminal.VT();seen=0;frames=[];s=None;ok=False
    with (out/'pty.raw').open('wb') as raw:
        try:
            s=editing['Session'](str(binary),str(out),env,raw)
            def take(label,data=None):
                nonlocal seen
                if data is not None:s.send(data)
                s.pump(.3)
                try:vt.feed(bytes(s.raw[seen:]))
                except (ValueError,IndexError) as exc:raise Infra('VT observer: '+str(exc)) from exc
                seen=len(s.raw)
                frames.append({'label':label,'rows':vt.rows(),'cursor':[vt.y,vt.x]})
            s.pump(1.2);take('startup')
            hits=[(y,r.index('foo.bar  baz')) for y,r in enumerate(vt.rows()) if 'foo.bar  baz' in r]
            if len(hits)!=1:raise Infra('fixture appears zero or multiple times')
            y,x=hits[0]
            if snapshot(vt,y,x)['mode']!='L':raise Infra('startup not L')
            take('enter-I',b'i')
            for i in range(3):take('position-'+str(i),RIGHT)
            take('leave-I',ESC)
            take('enter-W',b'w')
            if mode=='H':take('enter-H-borrowing-W',b'h')
            before=snapshot(vt,y,x)
            if before['document']!=SEED.decode().rstrip('\n') or before['caret']!=[0,3] or before['mode']!=mode:
                raise Infra('initial document/caret/mode control differs: '+repr(before))
            if via=='prompt':
                take('open-literal-prompt',b':')
                take('accept-'+command,command.encode()+b'\r')
            else:take('delivered-key-control',wire)
            after=snapshot(vt,y,x)
            # Cancel a refused prompt separately, then collapse the document
            # mode through Escape before inserting X. Do not hide its state.
            if after['mode']=='E-or-overlay':take('cancel-refused-prompt',ESC)
            take('collapse-to-L',ESC)
            if mode=='H' and snapshot(vt,y,x)['mode']=='W':
                # Escape in H returns to the mode H was entered from (W
                # here); one more Escape leaves W for L.
                take('collapse-W-to-L',ESC)
            collapsed=snapshot(vt,y,x)
            if collapsed['mode']!='L' or collapsed['caret'][0]!=0:
                raise Infra('could not collapse to L for saved-byte witness')
            take('insert-X',b'iX')
            if not s.ex('w'):raise Infra('save prompt did not open')
            saved=fixture.read_bytes()
            ok=contract_ok(after,saved,mode,target=target)
            expected=SEED[:target]+b'X'+SEED[target:]
            result={'mode':mode,'via':via,'command':command,'key_binding':'scratch C-<f12>' if bind else 'shipped Alt+Left',
                    'target':target,'before':before,'after':after,'collapsed':collapsed,
                    'saved_hex':saved.hex(),'expected_hex':expected.hex(),'ok':ok}
        finally:
            if s is not None and not s.quit():raise Infra('editor did not quit/reap cleanly')
            (out/'frames.json').write_text(json.dumps(frames,indent=2)+'\n')
    result['wait_status']=s.status
    (out/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--runtime',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--tag',required=True)
    a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    results=[];controls={};infra=False
    for mode in ('W','H'):
        for via in ('key','prompt'):
            name='alternate-unit-home-'+mode+'-'+via
            try:
                result=row(a.binary.resolve(),a.runtime.resolve(),out/name,mode,via)
                if via=='key':controls[mode]=result
                else:
                    control=controls.get(mode)
                    result['selection_matches_key']=bool(control and control['ok'] and result['after']['styles']==control['after']['styles'])
                    result['ok']=result['ok'] and result['selection_matches_key']
                result['name']=name;results.append(result)
                (out/name/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
                print(('PASS ' if result['ok'] else 'FAIL ')+a.tag+'-'+name,flush=True)
                print('OBSERVED '+json.dumps(result,sort_keys=True),flush=True)
            except (Infra,editing['SessionError'],OSError) as exc:
                infra=True;results.append({'name':name,'ok':False,'infra':str(exc)})
                print('INFRA '+a.tag+'-'+name+': '+str(exc),flush=True)
    receipt={'tag':a.tag,'binary':str(a.binary.resolve()),
             'binary_sha256':hashlib.sha256(a.binary.read_bytes()).hexdigest(),'rows':results}
    (out/'summary.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return 2 if infra else (0 if all(r['ok'] for r in results) else 1)


if __name__=='__main__':sys.exit(main())
