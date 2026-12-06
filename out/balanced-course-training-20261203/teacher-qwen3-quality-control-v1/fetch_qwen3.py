"""Download a pinned-by-file-SHA official ModelScope Qwen teacher snapshot."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import time


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def now():return datetime.now().astimezone().isoformat(timespec='seconds')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);args=ap.parse_args()
    from modelscope.hub.api import HubApi
    from modelscope.hub.snapshot_download import snapshot_download
    out=args.out;out.mkdir(parents=True,exist_ok=True)
    if (out/'verified-model.json').exists():raise FileExistsError('teacher snapshot already finalized')
    started=now();print('teacher_download_started_at='+started,flush=True)
    repo='Qwen/Qwen3-8B'
    allowed={'config.json','generation_config.json','tokenizer.json','tokenizer_config.json','vocab.json','merges.txt','model.safetensors.index.json','LICENSE'}
    entries=[r for r in HubApi().get_model_files(repo,revision='master',recursive=True)
             if r['Type']=='blob' and (r['Path'] in allowed or (r['Path'].startswith('model-') and r['Path'].endswith('.safetensors')))]
    if not entries or not any(r['Path'].endswith('.safetensors') for r in entries):raise ValueError('teacher files missing')
    for r in entries:
        if '/' in r['Path'] or '..' in r['Path'] or not r.get('Sha256'):raise ValueError('unexpected teacher path/hash')
    expected={'repository':repo,'provider':'official ModelScope Qwen','hf_reference_revision':'b968826d9c46dd6066d109eabc6255188de91218',
              'started_at':started,'requested_revision':'master; exact per-file revisions and SHA pinned before download','files':entries}
    p=out/'expected-model.json'
    if p.exists():
        previous=json.loads(p.read_text(encoding='utf-8'))
        if previous['files']!=entries:raise ValueError('remote snapshot changed during retry')
    else:p.write_text(json.dumps(expected,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('teacher_expected_bytes='+str(sum(r['Size'] for r in entries)),flush=True)
    model_dir=out/'model'
    snapshot_download(repo,revision='master',cache_dir=str(out/'cache'),local_dir=str(model_dir),allow_patterns=[r['Path'] for r in entries])
    observed=[]
    for r in entries:
        f=model_dir/r['Path'];actual=sha(f)
        if f.stat().st_size!=r['Size'] or actual!=r['Sha256']:raise ValueError('teacher integrity failure: '+r['Path'])
        observed.append({'file':r['Path'],'sha256':actual,'bytes':f.stat().st_size,'revision':r['Revision']})
        print('verified_teacher_file='+r['Path'],flush=True)
    result=dict(expected,files=observed,finished_at=now(),local_model_path=str(model_dir.resolve()),deployment=False,
                purpose='offline curriculum generation/review only; never student runtime replacement')
    (out/'verified-model.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('finished_at='+result['finished_at'],flush=True)


if __name__=='__main__':main()
