#!/usr/bin/env python3
"""Independent Save-As intent verdicts; collection success is not acceptance."""
from pathlib import Path
import os
SEED=b'foo.bar  baz\n'
OTHER=b'other buffer\n'
MARKER=b'OTHER_UNSAVED'+OTHER
OWNER_ERROR='textsnap_release: snapshot belongs to another buffer'

class Contract(Exception):pass

def need(ok,reason):
    if not ok:raise Contract(reason)

def body(hexbytes):return bytes.fromhex(hexbytes) if hexbytes is not None else None

def errors(rows):return [x.rstrip() for x in rows if x.startswith('E:')]

def _check(r,case,root):
    name=case['name'];obs=r['observations'];root=Path(root)
    need(body(r['original_hex'])==SEED,'original-file-changed')
    need(body(r['other_disk_hex'])==OTHER,'other-disk-file-changed')
    before=body(r['before_text_hex'])
    if name=='save-as-macro-buffer':
        need(before.startswith(b'# yew-macro: 1\n') and b'# events: 1\n' in before and b'macro rec_a = @[ l > ];' in before and before.endswith(b'})();\n'),'macro-source-intent')
    else:
        expected=(b'UNSAVED' if name in ('save-as-modified','save-as-readonly-destination','save-as-external-change-new-path') else b'')+SEED
        need(before==expected,'before-edit-intent')
    committing=case['operation'].startswith('commit-new-name')
    if not r['alive_after_first']:
        need(committing,'refusal-or-current-save-killed-editor')
        need(body(r['first_copy_hex'])==before,'incomplete-copy-before-exit')
        wait=r['cleanup']['wait_status']
        if wait is not None and os.WIFEXITED(wait) and os.WEXITSTATUS(wait)==4 and OWNER_ERROR in r.get('editor_log',''):
            raise Contract('snapshot-owner-after-commit')
        raise Contract('other-editor-exit-after-write')
    need(r['cleanup']['clean'] and r['cleanup']['wait_status']==0,'unclean-editor-exit')
    target=root/('fixture.txt' if name=='save-current-path' else 'copy.txt')
    def state(label,want,path,dirty=None):
        s=obs[label];need(body(s['hex'])==want,label+'-text')
        need(Path(s['path'])==path,label+'-active-name')
        need(s['frame_rows'][23].startswith(' L '),label+'-mode')
        if dirty is not None:need(('*' in s['frame_rows'][0])==dirty,label+'-dirty')
    if name in ('save-as-readonly-destination','save-as-refused-path'):
        need(r['first_copy_hex'] is None and r['copy_hex'] is None,'refused-path-created-copy')
        path='readonly/copy.txt' if name=='save-as-readonly-destination' else 'missing-parent/copy.txt'
        need(errors(r['first_write_rows'])==['E: could not write '+path],'refusal-error-text')
        state('before',before,root/'fixture.txt',name=='save-as-readonly-destination')
        state('after-first',before,root/'fixture.txt',name=='save-as-readonly-destination')
        return
    need(body(r['first_copy_hex'])==before,'first-copy-bytes')
    state('after-first',before,target,False)
    if name=='save-current-path':return
    if name=='save-as-second-unsaved':
        state('other-before',MARKER,root/'other.txt',True)
        state('other-after',MARKER,root/'other.txt',True)
    if name=='save-as-external-change-new-path':
        baseline=b'FIRST'+before;local=b'SECOND'+baseline
        need(r['alive_after_baseline_save'] and body(r['baseline_copy_hex'])==baseline,'new-baseline-not-accepted')
        state('new-baseline',baseline,target,False)
        state('before-external-mutation',local,target,True)
        need(r['alive_after_external_check'],'external-check-killed-editor')
        need(errors(r['external_error_rows'])==['E: file changed on disk - [o]verwrite [esc] cancel'],'external-change-error-text')
        need(body(r['external_disk_hex'])==b'EXTERNAL\n' and body(r['copy_hex'])==b'EXTERNAL\n','external-bytes-overwritten')
        state('after-external-error',local,target,True)
        return
    continued=before+b'#CONTINUED\n' if name=='save-as-macro-buffer' else b'Z'+before
    state('continued-before-save',continued,target,True)
    need(r['alive_after_continued_save'],'continued-save-killed-editor')
    state('after-continued-save',continued,target,False)
    if name=='save-as-macro-buffer':
        # C keeps the register writer after export; bare :w is NOT file export.
        need(body(r['continued_copy_hex'])==before,'macro-bare-write-policy')
        need(r['alive_after_explicit_macro_export'],'continued-macro-export-killed-editor')
        need(body(r['explicit_macro_copy_hex'])==continued and body(r['copy_hex'])==continued,'continued-macro-copy-bytes')
        state('after-explicit-macro-export',continued,target,False)
    else:
        need(body(r['continued_copy_hex'])==continued and body(r['copy_hex'])==continued,'continued-copy-bytes')

def validate(r,case,root):
    if r.get('body_error'):return {'kind':'infra','reason':'observer-setup: '+r['body_error']}
    try:
        _check(r,case,root)
    except Contract as e:return {'kind':'fail','reason':str(e)}
    except (KeyError,ValueError,TypeError) as e:return {'kind':'infra','reason':'incomplete-receipt: '+repr(e)}
    return {'kind':'pass','reason':'save-as-intent'}

def plant_exact(results,manifest):
    names=[c['name'] for c in manifest]
    need(len(names)==len(set(names)),'duplicate-manifest-row')
    need([r['name'] for r in results]==names,'missing-extra-reordered-or-duplicate-row')
    expected=[c['name'] for c in manifest if c['operation'].startswith('commit-new-name')]
    observed=[]
    for r in results:
        v=r['verdict'];need(v['kind']!='infra','plant-infrastructure-error')
        if v['kind']=='fail':
            need(v['reason']=='snapshot-owner-after-commit','plant-wrong-semantic-reason')
            observed.append(r['name'])
    need(observed==expected,'plant-missing-or-unexpected-red')
    return 'PLANT-SET exact expected='+str(len(expected))+' observed='+str(len(observed))+' missing=0 unexpected=0',expected
