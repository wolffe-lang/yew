#!/usr/bin/env python3
"""Save-As liveness, byte preservation, rollback and new-path disk baseline."""
import argparse,hashlib,json,os,platform,sys,traceback
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import observe
from check import validate,plant_exact,Contract

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--runtime',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--tag',choices=('c','port'),default='port')
    p.add_argument('--term',default='xterm-256color')
    p.add_argument('--case',action='append',default=[])
    p.add_argument('--expect-plant',action='store_true')
    a=p.parse_args();binary=a.binary.resolve();runtime=a.runtime.resolve();out=a.output.resolve()
    manifest=json.loads((HERE/'manifest.json').read_text());names=[c['name'] for c in manifest]
    if len(names)!=len(set(names)) or not set(a.case)<=set(names):p.error('unknown case or duplicate manifest')
    if a.expect_plant and a.case:p.error('exact plant gate requires the whole manifest')
    if out.exists():p.error('preserve existing records; choose a fresh output directory')
    if not binary.is_file() or not os.access(binary,os.X_OK) or not runtime.is_dir():p.error('binary/runtime prerequisite missing')
    out.mkdir(parents=True)
    results=[];r=observe.api();item={'tag':a.tag,'binary':binary,'runtime':runtime,'term':a.term}
    for case in manifest:
        name=case['name']
        if a.case and name not in a.case:continue
        dest=out/name
        try:data=observe.row(r,item,name,dest)
        except BaseException:
            data={'editor':a.tag,'case':name,'body_error':traceback.format_exc(),'observations':{}}
            dest.mkdir(parents=True,exist_ok=True)
        data['editor_log']=(dest/'editor.log').read_text(errors='replace') if (dest/'editor.log').exists() else ''
        verdict=validate(data,case,dest)
        results.append({'name':name,'verdict':verdict,'receipt':data})
        (dest/'receipt.json').write_text(json.dumps(data,indent=2)+'\n')
        print(('PASS' if verdict['kind']=='pass' else 'FAIL' if verdict['kind']=='fail' else 'ERROR')+' '+name+': '+verdict['reason'],flush=True)
    code=2 if any(x['verdict']['kind']=='infra' for x in results) else int(any(x['verdict']['kind']=='fail' for x in results))
    if a.expect_plant:
        try:
            line,expected=plant_exact(results,manifest);print(line,flush=True);print('PLANT-ROWS '+','.join(expected),flush=True);code=0
        except Contract as e:print('PLANT-SET REFUSED '+str(e),flush=True);code=2
    doc={'tag':a.tag,'platform':platform.system()+'-'+platform.machine(),'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'manifest_sha256':hashlib.sha256((HERE/'manifest.json').read_bytes()).hexdigest(),'expect_plant':a.expect_plant,'results':results,'exit':code}
    (out/'summary.json').write_text(json.dumps(doc,indent=2)+'\n');(out/'complete.exit').write_text(str(code)+'\n')
    print('save-as: '+('GREEN' if code==0 else 'RED')+' rows='+str(len(results)),flush=True)
    return code
if __name__=='__main__':raise SystemExit(main())
