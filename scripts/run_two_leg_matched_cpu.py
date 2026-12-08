"""Score the exact locked 1920 prompts on two matched 1000-step checkpoints in serial."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

MODELS={'fixed-1000':('anchored-S-plus-small-triad-only-20261202-v1','5ce0c5bcdcb1e7f98cc9af9ba1d789d5e91132cd915b0fe810fb1b9a8a04b8ad'),
        'renamed-1000':('triad-per-visit-name-comparison-20261202-v1','b90ab032f45add5ba11ad3504e3d9aa7d7d42feb538208840b3a6def39f3fd45')}


def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def put(p,obj):
    with p.open('x',encoding='utf8',newline='\n') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')


def main():
    cwd=Path.cwd();previous=cwd.parent/'two-leg-factorial-fixed-6000-cpu-20261202-v1'
    if os.environ.get('CUDA_VISIBLE_DEVICES')!='' or os.getpriority(os.PRIO_PROCESS,0)!=12:
        raise RuntimeError('CPU-only low-priority process required')
    if sha(previous/'delivery.json')!='34153b4b703de2cb9fc1eece312cdc576fb27dbd5f181499dec1866142f35f70':raise ValueError('original delivery differs')
    reference=json.loads((previous/'delivery.json').read_bytes());base=json.loads((previous/'inputs-freeze.json').read_bytes())
    for f,h in reference.items():
        if sha(previous/f)!=h:raise ValueError('original scorer or cases changed '+f)
    for name,(parent,digest) in MODELS.items():
        snap=cwd.parent/parent/'train/candidate.step1000.json';side=snap.with_name(snap.name+'.meta.json')
        info=json.loads(side.read_bytes())
        if sha(snap)!=digest or info['steps_done']!=1000 or info['checkpoint_sha256']!=digest:raise ValueError('incorrect checkpoint')
        out=cwd/name;out.mkdir(exist_ok=False);pack=out/'pack';pack.mkdir()
        for f in reference:
            if f!='inputs-freeze.json':os.link(previous/f,pack/f)
        refs=out/'observed-prefix.bin'
        with (snap.parent/'ordered-draws.bin').open('rb') as f:raw=f.read(720000)
        with refs.open('xb') as f:f.write(raw)
        if len(raw)!=720000 or sha(refs)!=info['draw_hashes']['all']:raise ValueError('actual physical row prefix differs')
        put(out/'snapshot-lock.json',{'checkpoint_sha256':digest,'steps_done':1000,'sidecar_sha256':sha(side),
            'actual_1000_draws_sha256':sha(refs),'initial_6000_cases_sha256':base['cases_sha256'],'source_6000_delivery_sha256':sha(previous/'delivery.json'),
            'inherited_row_membership_reference':'constant 6000-step fixed-name reference; independently regrade exact 1000-step membership using attached actual prefix'})
        put(pack/'inputs-freeze.json',{**base,'model_sha256':digest,'actual_exposure_scope':'case annotations identify the original fixed-6000 exposure stratum across both paired models','parent_6000_freeze_sha256':sha(previous/'inputs-freeze.json')})
        put(pack/'delivery.json',{**reference,'inputs-freeze.json':sha(pack/'inputs-freeze.json')})
        subprocess.run([sys.executable,'-u',str(pack/'score_two_leg_factorial.py'),'--model',str(snap),'--out',str(out/'results'),'--pack',str(pack)],check=True)
        print('completed '+name,flush=True)


if __name__=='__main__':main()
