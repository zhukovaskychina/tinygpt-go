import hashlib,json,sys,shlex
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1];PREP=REPO/'out/elementary-training-prep-20261204-v1'
sys.path.insert(0,str(REPO/'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect,run
REMOTE='/root/autodl-tmp/elementary-context8k-20261204-v1';OLD='/root/autodl-tmp/elementary-training-prep-20261204-v1';PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
c=connect();(ROOT/'prior').mkdir(exist_ok=True)
try:
    run(c,['mkdir','-p',*[REMOTE+'/'+n for n in ['scripts','tools','reference','init','prior','reports','package']]])
    with c.open_sftp() as s:
        for path in list((ROOT/'scripts').glob('*.py'))+[ROOT/'tools/torch_gpt.py',ROOT/'reference/persona.json',ROOT/'reference/vocabulary.json']:
            s.put(str(path),REMOTE+'/'+path.relative_to(ROOT).as_posix())
        s.get(OLD+'/student-training-v1/run.meta.json',str(ROOT/'prior/run.meta.json'),max_concurrent_prefetch_requests=32)
        meta=json.loads((ROOT/'prior/run.meta.json').read_text());assert meta['status']=='stopped' and meta['steps']==91 and meta['stopped_at']
        checkpoint=meta['last_complete_checkpoint']['path'];s.get(checkpoint+'.meta.json',str(ROOT/'prior/checkpoint.meta.json'))
        cm=json.loads((ROOT/'prior/checkpoint.meta.json').read_text())
        for k,v in cm['exposure'].items():
            local=ROOT/'prior'/(k+'.exposure.u8');s.get(OLD+'/student-training-v1/'+cm['exposure_directory']+'/'+v['exposure_file'],str(local))
            if hashlib.sha256(local.read_bytes()).hexdigest()!=v['exposure_sha256'] or max(local.read_bytes())>1:raise ValueError('prior exposure differs or already repeated')
            s.put(str(local),REMOTE+'/prior/'+local.name)
        name='mixed-'+datetime.now().astimezone().strftime('%Y-%m-%d-%H%M%S')+'-stop91-context-eight-k-init.json'
        selection={'source_checkpoint':checkpoint,'source_sha256':meta['last_complete_checkpoint']['sha256'],'source_steps':91,'selected_name':name,'remote_root':REMOTE,'interpreter':PY,'deployment':False}
        (ROOT/'init-selection.json').write_text(json.dumps(selection,indent=2)+'\n')
        s.put(str(ROOT/'init-selection.json'),REMOTE+'/init-selection.json')
    argv=[PY,'-u',REMOTE+'/scripts/migrate_course_checkpoint.py','--init',checkpoint,'--vocab',REMOTE+'/reference/vocabulary.json','--context','8192','--seed','20261204','--out',REMOTE+'/init/'+name,'--verify-torch']
    code="import pathlib,subprocess,json; p=pathlib.Path(%r); f=p.open('xb'); q=subprocess.Popen(json.loads(%r),stdout=f,stderr=subprocess.STDOUT,start_new_session=True); print(q.pid)"%(REMOTE+'/reports/migrate-init.log',json.dumps(argv))
    print('migration_pid='+run(c,[PY,'-c',code])[0],flush=True);print(json.dumps(selection),flush=True)
finally:c.close()
