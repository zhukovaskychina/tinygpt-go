import json
from gpu_io import ROOT,REMOTE,PY,connect,run,put,launch
c=connect()
try:
    frozen=json.loads((ROOT/'frozen-inputs.json').read_text())
    for relative in list(frozen['files'])+['frozen-inputs.json','source/final_preflight_remote.py']:
        if relative.startswith('package/') and relative not in ('package/manifest.training.json',):continue
        if relative.startswith('init/'):continue
        put(c,relative)
    print('final_preflight_pid='+launch(c,[PY,'-u',REMOTE+'/source/final_preflight_remote.py'],'final-preflight'),flush=True)
finally:c.close()
