import json,sys
from pathlib import Path
from gpu_io import ROOT,REMOTE,PY,TEACHER,connect,put,get,run,launch
c=connect()
try:
    for relative in ['scripts/eval_tools_inputschema.py','evaluation/tools.closedloop.opened100.jsonl','baseline-content-prepared/jobs.jsonl']:
        put(c,relative)
    name=json.loads((ROOT/'init-selection.json').read_text())['selected_name']
    tools=[PY,'-u',REMOTE+'/scripts/eval_tools_inputschema.py','--model',REMOTE+'/init/'+name,'--data',REMOTE+'/evaluation/tools.closedloop.opened100.jsonl','--persona',REMOTE+'/reference/persona.json','--out',REMOTE+'/baseline-tools-closedloop','--tools-dir',REMOTE+'/tools','--device','cuda','--limit','100','--tokens','192']
    print('tools_pid='+launch(c,tools,'baseline-tools-closedloop'),flush=True)
    teacher=[PY,'-u',REMOTE+'/scripts/teacher_course_worker.py','--model',TEACHER,'--jobs',REMOTE+'/baseline-content-prepared/jobs.jsonl','--out',REMOTE+'/baseline-content-receipts.jsonl','--batch','24','--seed','20261204']
    print('teacher_pid='+launch(c,teacher,'baseline-content-teacher',{'PYTHONPATH':'/root/autodl-tmp/knowledge-fast-kernels-20261204-v1/packages','PYTHONUNBUFFERED':'1'}),flush=True)
    with c.open_sftp() as s:s.get(str(Path(TEACHER).parent/'verified-model.json').replace('\\','/'),str(ROOT/'reference/verified-teacher-model.json'))
finally:c.close()
