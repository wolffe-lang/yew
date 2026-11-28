#!/usr/bin/env python3
"""Observe every caller of the shared unit-motion handler.

Key controls use a scratch Ctrl+F12 binding to the exact named command;
this does not claim that every command has a shipped W/H binding.
Each command and each delivery starts with a fresh file, mode and byte3.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

spec=importlib.util.spec_from_file_location('prompt_rows',Path(__file__).with_name('run.py'))
rows=importlib.util.module_from_spec(spec);spec.loader.exec_module(rows)
COMMANDS=(('next',4),('prev',0),('home',3),('end',4),('next_alt',9),('prev_alt',0),
          ('home_alt',0),('end_alt',7),('up_alt',0),('down_alt',9))
WIRE=b'\x1b[24;5~'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--runtime',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--tag',required=True)
    a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    results=[];infra=False
    for short,target in COMMANDS:
        command='move.unit.'+short
        for mode in ('W','H'):
            control=None
            for via in ('key','prompt'):
                name=short+'-'+mode+'-'+via
                try:
                    r=rows.row(a.binary.resolve(),a.runtime.resolve(),out/name,mode,via,
                               command=command,wire=WIRE,target=target,bind=True)
                    if via=='key':control=r
                    else:
                        r['selection_matches_key']=bool(control and control['ok'] and r['after']['styles']==control['after']['styles'])
                        r['ok']=r['ok'] and r['selection_matches_key']
                    r['name']=name;results.append(r)
                    (out/name/'receipt.json').write_text(json.dumps(r,indent=2)+'\n')
                    print(('PASS ' if r['ok'] else 'FAIL ')+a.tag+' '+command+' '+mode+' '+via+
                          ' after='+r['after']['mode']+' caret='+repr(r['after']['caret']),flush=True)
                except (rows.Infra,rows.editing['SessionError'],OSError) as exc:
                    infra=True;results.append({'command':command,'mode':mode,'via':via,'ok':False,'infra':str(exc)})
                    print('INFRA '+a.tag+' '+name+': '+str(exc),flush=True)
    (out/'summary.json').write_text(json.dumps({'tag':a.tag,'binary_sha256':hashlib.sha256(a.binary.read_bytes()).hexdigest(),'rows':results},indent=2)+'\n')
    return 2 if infra else (0 if all(r['ok'] for r in results) else 1)

if __name__=='__main__':sys.exit(main())
