import json,sys
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
sys.path.insert(0,str(REPO/'out/elementary-gpu3-training-20261204-v1/source'));sys.path.insert(0,str(ROOT/'scripts'))
from gpu3_io import connect,run
from course_row_contract import sha
REMOTE='/root/autodl-tmp/elementary-context8k-20261204-v1';PY='/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python'
def save(p,x):
    with p.open('x',encoding='utf-8') as f:f.write(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
c=connect()
try:
    with c.open_sftp() as s:s.put(str(ROOT/'scripts/probe_context8k.py'),REMOTE+'/scripts/probe_context8k.py')
    a,b,n=run(c,[PY,'-u',REMOTE+'/scripts/probe_context8k.py','--batch-size','4'],check=False);(ROOT/'reports/probe-b4.log').write_text(a+b,encoding='utf-8')
    if n:raise RuntimeError('4x8192 numerical probe failed; choose smaller microbatch explicitly')
    print(a,flush=True)
    with c.open_sftp() as s:s.get(REMOTE+'/reports/context8k-numerical-probe-b4.json',str(ROOT/'reports/context8k-numerical-probe-b4.json'))
    m=json.loads((ROOT/'package/manifest.candidate.json').read_text());reader=json.loads((ROOT/'reader-check/frozen.json').read_text());m['gates_passed']=True
    for key in ('semantic_content_characters','gate_semantic_content_characters'):m[key]=reader['content_budget'][key]
    m['readiness_scope']='8K loading, data, finite cumulative exposure and numerical preflight; model ability remains unaccepted';save(ROOT/'package/manifest.training.json',m)
    selection=json.loads((ROOT/'init-selection.json').read_text());meta=json.loads((ROOT/'init'/(selection['selected_name']+'.meta.json')).read_text());config={'manifest':'package/manifest.training.json','init':'init/'+selection['selected_name'],'output':'student-training-v1','steps':512,'macro_batch':m['plan']['batch'],'microbatch':64,'max-microbatch-attention':268435456,'lr':.0001,'answer-aux-weight':.5,'seed':20261204,'log-every':10,'save-every':128,'deployment':False,'init_is_weights_only':True};save(ROOT/'training-config.json',config)
    files={}
    for path in list((ROOT/'scripts').glob('*.py'))+[ROOT/'tools/torch_gpt.py',ROOT/'reference/persona.json',ROOT/'reference/vocabulary.json',ROOT/'init-selection.json',ROOT/'training-config.json',ROOT/'package/manifest.training.json']+list((ROOT/'prior').glob('*.u8')):
        files[path.relative_to(ROOT).as_posix()]=sha(path)
    for desc in m['pools'].values():files[(Path('package')/desc['path']).as_posix()]=desc['sha256']
    files[config['init']]=meta['checkpoint_sha256'];save(ROOT/'frozen-inputs.json',{'created_at':datetime.now().astimezone().isoformat(),'files':files,'deployment':False,'prior_stage':'2K stopped at update91; cumulative exposure ceiling2'})
    with c.open_sftp() as s:
        for path in [ROOT/'scripts/run_context8k.py',ROOT/'training-config.json',ROOT/'frozen-inputs.json',ROOT/'package/manifest.training.json']:s.put(str(path),REMOTE+'/'+path.relative_to(ROOT).as_posix())
    print(run(c,[PY,'-u',REMOTE+'/scripts/run_context8k.py'])[0],flush=True)
    args=[PY,'-u',REMOTE+'/scripts/run_context8k.py','--train'];code="import pathlib,subprocess,json,datetime; p=pathlib.Path(%r); assert not (p/'student-training-v1').exists(); f=(p/'reports/student-training-v1.log').open('xb'); q=subprocess.Popen(json.loads(%r),stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True); (p/'reports/student-training-v1.pid').write_text(str(q.pid)); print(json.dumps({'pid':q.pid,'launched_at':datetime.datetime.now().astimezone().isoformat(),'deployment':False}))"%(REMOTE,json.dumps(args))
    output=run(c,[PY,'-c',code])[0];save(ROOT/'reports/launch.json',json.loads(output));print(output,flush=True)
finally:c.close()
