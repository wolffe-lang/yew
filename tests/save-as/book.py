#!/usr/bin/env python3
"""Port book contract: unchanged C bytes, one exact binary-version provenance line."""
import argparse,hashlib,importlib.util,json,os,re,subprocess,sys,traceback
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
import observe
BEGIN=b'<!-- yew-recording:start -->\n```text\n'
END=b'```\n<!-- yew-recording:end -->'
HEADER=b'# recorded-with: yew '

def marked(doc,begin,end):
    if doc.count(begin)!=1 or doc.count(end)!=1:raise ValueError('missing/duplicate book markers')
    return doc.split(begin,1)[1].split(end,1)[0]

def version_line(stdout):
    first=stdout.splitlines()[0] if stdout.splitlines() else b''
    if not re.fullmatch(rb'yew [^\r\n]+',first):raise ValueError('binary version output has no exact yew version line')
    return b'# recorded-with: '+first+b'\n'

def compare(expected,actual,binary_version):
    wanted=version_line(binary_version)
    lines=expected.splitlines(keepends=True);indexes=[i for i,s in enumerate(lines) if s.startswith(HEADER)]
    if len(indexes)!=1:raise ValueError('C book must contain exactly one provenance line')
    actual_lines=actual.splitlines(keepends=True)
    if sum(s.startswith(HEADER) for s in actual_lines)!=1:raise ValueError('generated provenance line missing/duplicated')
    changed=list(lines);changed[indexes[0]]=wanted
    if b''.join(changed)!=actual:raise ValueError('recording differs beyond the exact own-version line')
    return {'C_line':lines[indexes[0]].decode().rstrip('\n'),'port_line':wanted.decode().rstrip('\n'),'other_bytes_exact':True,'generated_sha256':hashlib.sha256(actual).hexdigest()}

def run(binary,runtime,oracle,out,tag):
    out.mkdir(parents=True,exist_ok=False)
    for n in ('home','config','state','cache','tmp'):(out/n).mkdir()
    export=out/'recording.fl';dump=out/'before.bin';fixture=out/'fixture.txt';seed=b'id\nname\ncreated_at\n';fixture.write_bytes(seed)
    script='import buf; import span; import io; io.write('+json.dumps(str(dump))+', span.text(buf.span(buf.current(), 0, buf.len(buf.current()))));'
    cfg=out/'config/yew';cfg.mkdir();(cfg/'init.fl').write_text('bind("L", "C-<f5>", "ed.quit_force")\nbind("L", "C-<f6>", "ed.fl.eval", {sarg: '+json.dumps(script)+'})\n')
    env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':str(out/'home'),'XDG_CONFIG_HOME':str(out/'config'),'XDG_STATE_HOME':str(out/'state'),'XDG_CACHE_HOME':str(out/'cache'),'TMPDIR':str(out/'tmp'),'SHELL':'/bin/sh','TERM':'xterm-256color','LANG':'C.UTF-8','YEW_RUNTIME_DIR':str(runtime),'YEW_LOG':str(out/'editor.log'),'YEW_CLIPBOARD':'none','YEW_OSC52':'off','ROW_SUFFIX':'txt'}
    vp=subprocess.run([str(binary),'--version'],cwd=out,env=env,text=False,capture_output=True)
    if vp.returncode:raise RuntimeError('binary version prerequisite failed')
    own=version_line(vp.stdout);(out/'binary-version.stdout').write_bytes(vp.stdout)
    docpath=oracle/'docs/fletch-book/01-arrows-to-programs.md';doc=docpath.read_bytes();expected=marked(doc,BEGIN,END)
    keys=marked(doc,b'<!-- yew-recording-keys:start -->\n```keys\n',b'```\n<!-- yew-recording-keys:end -->').decode('ascii').splitlines()
    if not keys or keys[0]!='case: s59_book_recording':raise ValueError('unexpected book key fixture')
    tokens=' '.join(keys[1:]).split();mapping={'<left>':b'\x1b[D','<end>':b'\x1b[F','<esc>':b'\x1b','<comma>':b',','<down>':b'\x1b[B'}
    wires=[]
    for token in tokens:
        if token in mapping:wires.append(mapping[token])
        elif len(token)==1 and token.isascii():wires.append(token.encode())
        else:raise ValueError('unknown canonical book key '+token)
    r=observe.api();vt=r.terminal.VT();seen=0;s=None;frames=[];result={'tag':tag,'phase':'setup','comparison_reached':False,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'C_book_sha256':hashlib.sha256(doc).hexdigest(),'binary_version_hex':vp.stdout.hex(),'error':None}
    with (out/'pty.raw').open('wb') as raw:
        def sync(label):
            nonlocal seen
            vt.feed(bytes(s.raw[seen:]));seen=len(s.raw);frames.append({'label':label,'rows':vt.rows(),'cursor':[vt.y,vt.x]})
        def take(label,data=None):
            if data is not None:s.send(data)
            s.pump(.3);sync(label)
        try:
            s=r.editing['Session'](str(binary),str(out),env,raw)
            observe.wait_fixture(s,vt,sync,needle='created_at')
            take('record-a',b'qa');observe.require_recording(vt.rows())
            for i,wire in enumerate(wires):take('book-key-'+str(i),wire)
            take('stop',b'q');assert 'recorded @a (10 events,' in vt.rows()[23],'book recording event count'
            take('browser',b'Q');take('edit-register',b'e');observe.require_macro_buffer(vt.rows())
            take('read-source',b'\x1b[17;5~');assert dump.is_file(),'macro source query failed';before=dump.read_bytes();result['before_hex']=before.hex()
            result['phase']='save';assert s.ex('w '+str(export)),'save-as input not delivered';take('after-save');result['alive_after_save']=s.alive();result['saved_hex']=export.read_bytes().hex() if export.exists() else None
            if not result['alive_after_save']:raise AssertionError('book editor exited before provenance comparison')
            assert export.is_file() and export.read_bytes()==before,'book source copy incomplete'
            result['phase']='compare';result['comparison_reached']=True;result['difference']=compare(expected,export.read_bytes(),vp.stdout)
            result['phase']='done'
        except BaseException:result['error']=traceback.format_exc()
        finally:
            result['cleanup']=observe.direct_quit(s,sync) if s is not None else {'clean':False,'wait_status':None}
            (out/'frames.json').write_text(json.dumps(frames,indent=2)+'\n')
    log=(out/'editor.log').read_text(errors='replace') if (out/'editor.log').exists() else ''
    if result['error']:
        if result['phase']=='save' and not result.get('alive_after_save',True) and 'textsnap_release: snapshot belongs to another buffer' in log:result['verdict']={'kind':'fail','reason':'snapshot-owner-before-book-comparison'}
        else:result['verdict']={'kind':'infra' if result['phase']=='setup' else 'fail','reason':result['phase']+'-contract'}
    elif not result['cleanup']['clean']:result['verdict']={'kind':'fail','reason':'unclean-book-exit'}
    else:result['verdict']={'kind':'pass','reason':'exact-own-version-only'}
    (out/'receipt.json').write_text(json.dumps(result,indent=2)+'\n');return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--binary',type=Path,required=True);p.add_argument('--runtime',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--tag',choices=('c','port'),default='port');a=p.parse_args()
    if a.output.exists():p.error('preserve previous evidence; fresh output required')
    try:r=run(a.binary.resolve(),a.runtime.resolve(),a.oracle.resolve(),a.output.resolve(),a.tag)
    except BaseException:
        a.output.mkdir(parents=True,exist_ok=True);(a.output/'error.txt').write_text(traceback.format_exc());print('ERROR book-recording-own-version: setup',flush=True);return 2
    v=r['verdict'];print(('PASS' if v['kind']=='pass' else 'ERROR' if v['kind']=='infra' else 'FAIL')+' book-recording-own-version: '+v['reason'],flush=True)
    if v['kind']=='pass':print(json.dumps(r['difference'],sort_keys=True),flush=True)
    return 0 if v['kind']=='pass' else 2 if v['kind']=='infra' else 1
if __name__=='__main__':raise SystemExit(main())
