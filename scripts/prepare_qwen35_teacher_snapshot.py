"""CPU/disk-only official ModelScope download with pre-frozen per-file SHA.

HF reference revision is recorded independently; byte equality is measured per
file, never assumed. This script does not import torch or load any model.
"""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import threading
import time
import traceback

REPO='Qwen/Qwen3.5-9B'
REQUIRED={'README.md','LICENSE','config.json','chat_template.jinja','tokenizer.json','tokenizer_config.json','merges.txt','vocab.json','model.safetensors.index.json'}
HF_API_SHA='9de685b4d0529033debfc67848db4bad28da6e151ea51920418fdd4d9979f2b4'


def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write_new(path,value):
    with path.open('x',encoding='utf8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
def select_files(entries):
    selected=[x for x in entries if x['Type']=='blob' and '/' not in x['Path'] and (
        x['Path'].endswith(('.json','.txt','.jinja','.safetensors')) or x['Path'] in ('README.md','LICENSE'))]
    names={x['Path'] for x in selected}
    if not REQUIRED<=names or not any(x.endswith('.safetensors') for x in names):raise ValueError('required teacher files missing')
    for x in selected:
        if '..' in x['Path'] or not x.get('Sha256') or len(x['Sha256'])!=64:raise ValueError('unsafe or unpinned file')
    return sorted(selected,key=lambda x:x['Path'])


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);ap.add_argument('--hf-reference-api',type=Path,required=True)
    args=ap.parse_args();started=now();clock=time.monotonic()
    print('qwen35_download_started_at='+started+' pid='+str(os.getpid())+' cpu_disk_only=true',flush=True)
    args.out.mkdir(parents=True,exist_ok=True)
    if (args.out/'verified-model.json').exists():raise FileExistsError('snapshot already finalized')
    if sha(args.hf_reference_api)!=HF_API_SHA:raise ValueError('HF reference API freeze differs')
    hf=json.loads(args.hf_reference_api.read_text(encoding='utf8'));assert hf['id']==REPO and len(hf['sha'])==40
    hf_files={x['rfilename']:x for x in hf['siblings']}
    run=dict(started_at=started,pid=os.getpid(),status='preparing',purpose='offline curriculum review only',
        deployment=False,cpu_disk_only=True,cuda_model_loaded=False,student_training_performed=False,
        script_sha256=sha(__file__),hf_reference_api_sha256=HF_API_SHA,hf_reference_revision=hf['sha'])
    run_path=args.out/('download-run-'+str(os.getpid())+'.meta.json');write_new(run_path,run)
    stop=threading.Event()
    def heartbeat():
        while not stop.wait(10):print('qwen35_download_heartbeat elapsed_seconds='+str(round(time.monotonic()-clock,1)),flush=True)
    thread=threading.Thread(target=heartbeat,daemon=True);thread.start()
    try:
        from modelscope.hub.api import HubApi
        from modelscope.hub.snapshot_download import snapshot_download
        entries=select_files(HubApi().get_model_files(REPO,revision='master',recursive=True))
        expected=dict(repository=REPO,provider='official ModelScope Qwen',hf_reference_revision=hf['sha'],
             hf_reference_api_sha256=HF_API_SHA,requested_revision='master; exact individual revisions and SHA frozen before download',
             files=entries,purpose='offline curriculum review only; never student runtime replacement',deployment=False,started_at=started)
        p=args.out/'expected-model.json'
        if p.exists():
            old=json.loads(p.read_text(encoding='utf8'))
            if old['files']!=entries or old['hf_reference_revision']!=hf['sha']:raise ValueError('provider reference drifted; preserve previous expected files')
        else:write_new(p,expected)
        print('expected_frozen files='+str(len(entries))+' bytes='+str(sum(x['Size'] for x in entries))+' expected_sha256='+sha(p),flush=True)
        model=args.out/'model'
        snapshot_download(REPO,revision='master',cache_dir=str(args.out/'cache'),local_dir=str(model),allow_patterns=[x['Path'] for x in entries])
        observed=[]
        for entry in entries:
            path=model/entry['Path'];actual=sha(path)
            if path.stat().st_size!=entry['Size'] or actual!=entry['Sha256']:raise ValueError('ModelScope file integrity failure: '+entry['Path'])
            reference=hf_files.get(entry['Path']);comparison=dict(hf_reference_present=reference is not None)
            if reference:
                if reference.get('lfs',{}).get('sha256'):
                    comparison.update(hf_digest_kind='sha256_lfs',hf_reference_digest=reference['lfs']['sha256'],hf_reference_bytes_match=actual==reference['lfs']['sha256'])
                else:
                    data=path.read_bytes();blob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
                    comparison.update(hf_digest_kind='git_blob_sha1',hf_reference_digest=reference.get('blobId'),hf_observed_git_blob_sha1=blob,
                                      hf_reference_bytes_match=blob==reference.get('blobId'))
            observed.append(dict(file=entry['Path'],sha256=actual,bytes=path.stat().st_size,revision=entry['Revision'],**comparison))
            print('verified_teacher_file='+entry['Path']+' hf_bytes_match='+str(comparison.get('hf_reference_bytes_match')),flush=True)
        index=json.loads((model/'model.safetensors.index.json').read_text(encoding='utf8'))
        needed=set(index['weight_map'].values())
        if not needed<={x['file'] for x in observed}:raise ValueError('index references missing weights')
        result=dict(expected,files=observed,local_model_path=str(model.resolve()),finished_at=now(),cuda_model_loaded=False,
                    expected_manifest_sha256=sha(p),download_script_sha256=sha(__file__),
                    hf_reference_equality_not_assumed=True,quality_calibration_pending=True)
        write_new(args.out/'verified-model.json',result)
        run.update(status='complete',finished_at=now(),verified_manifest_sha256=sha(args.out/'verified-model.json'))
    except BaseException:
        run.update(status='failed',stopped_at=now(),error=traceback.format_exc());raise
    finally:
        stop.set();thread.join(timeout=1)
        run_path.write_text(json.dumps(run,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        print('finished_at='+run.get('finished_at',run.get('stopped_at',now()))+' status='+run['status'],flush=True)


if __name__=='__main__':main()
