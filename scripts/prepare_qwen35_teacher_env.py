"""Prepare an isolated fixed Transformers teacher env; CPU imports only."""
from datetime import datetime
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

WHEEL_SHA='50ac8c89c3c7033444fb3f9f53138096b997ebb70d4b5e50a2e810bf12d3d29a'


def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    root=Path(__file__).resolve().parent;env=root/'env';wheel=root/'transformers-5.3.0-py3-none-any.whl'
    print('qwen35_env_started_at='+now()+' pid='+str(os.getpid())+' cpu_imports_only=true',flush=True)
    if sha(wheel)!=WHEEL_SHA:raise ValueError('fixed official PyPI wheel hash mismatch')
    if env.exists():raise FileExistsError('do not overwrite existing environment')
    state=dict(started_at=now(),pid=os.getpid(),base_python=sys.executable,base_prefix=sys.prefix,
         status='preparing',cpu_only=True,cuda_model_loaded=False,student_training_performed=False,deployment=False,
         purpose='offline teacher review compatibility preparation',script_sha256=sha(__file__),transformers_wheel_sha256=WHEEL_SHA)
    meta=root/'environment-preparation.meta.json'
    def save():meta.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    save()
    try:
        subprocess.run([sys.executable,'-m','venv','--system-site-packages',str(env)],check=True)
        py=str(env/'bin/python')
        command=[py,'-m','pip','install','--dry-run','--report',str(root/'dependency-resolution.json'),
                 '--index-url','https://pypi.org/simple',str(wheel)]
        print('phase=resolve_fixed_wheel started_at='+now(),flush=True);subprocess.run(command,check=True)
        report=json.loads((root/'dependency-resolution.json').read_text(encoding='utf8'))
        lines=[]
        for item in report['install']:
            name=item['metadata']['name'];download=item['download_info'];digest=download['archive_info']['hashes']['sha256']
            if name.lower()=='torch' or name.lower().startswith('nvidia-'):raise ValueError('resolution unexpectedly replaces inherited torch/CUDA')
            lines.append(name+' @ '+download['url']+' --hash=sha256:'+digest)
        lock=root/'resolved-artifacts.requirements.txt';lock.write_text('\n'.join(lines)+'\n',encoding='utf8')
        state['resolved_artifacts_lock_sha256']=sha(lock);save()
        print('phase=install_pre_frozen_artifacts count='+str(len(lines))+' started_at='+now(),flush=True)
        subprocess.run([py,'-m','pip','install','--no-deps','--require-hashes','--report',str(root/'installed-artifacts.json'),'-r',str(lock)],check=True)
        # Import official classes/configs; never instantiate any model or call
        # CUDA initialization. No user corpus is sent to an external service.
        probe=r'''
import hashlib,importlib.metadata,inspect,json,sys
from pathlib import Path
import torch,transformers
from transformers import AutoConfig,Qwen3_5ForCausalLM,Qwen3_5TextConfig
root=Path(sys.argv[1])
assert transformers.__version__=='5.3.0'
assert torch.__version__=='2.12.1+cu130',torch.__version__
assert not torch.cuda.is_initialized()
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
cfg=AutoConfig.from_pretrained(root/'reference-config',local_files_only=True,trust_remote_code=False)
text=Qwen3_5TextConfig.from_pretrained(root/'reference-config',local_files_only=True,trust_remote_code=False)
assert cfg.model_type=='qwen3_5' and text.model_type=='qwen3_5_text'
assert Qwen3_5ForCausalLM.config_class.model_type=='qwen3_5_text'
assert 'logits_to_keep' in inspect.signature(Qwen3_5ForCausalLM.forward).parameters
dist=importlib.metadata.distribution('torch')
paths=[Path(torch.__file__),Path(torch._C.__file__),Path(torch.version.__file__),Path(dist._path)/'METADATA',Path(dist._path)/'RECORD',Path(inspect.getfile(Qwen3_5ForCausalLM))]
result=dict(python=sys.version,python_executable=sys.executable,transformers=transformers.__version__,torch=torch.__version__,cuda_build=torch.version.cuda,
 torch_module_path=torch.__file__,torch_distribution_path=str(dist._path),forward_signature=str(inspect.signature(Qwen3_5ForCausalLM.forward)),
 class_name=Qwen3_5ForCausalLM.__name__,class_config_model_type=Qwen3_5ForCausalLM.config_class.model_type,
 actual_outer_config_model_type=cfg.model_type,actual_text_config_model_type=text.model_type,
 module_file_sha256={str(p):sha(p) for p in paths},packages={d.metadata['Name']:d.version for d in importlib.metadata.distributions()},
 cuda_initialized=torch.cuda.is_initialized(),model_instantiated=False,cuda_model_loaded=False,deployment=False)
(root/'cpu-import-compatibility.json').write_text(json.dumps(result,indent=2)+'\n')
print('cpu_import_verified torch='+torch.__version__+' transformers='+transformers.__version__+' class='+Qwen3_5ForCausalLM.__name__+' cuda_initialized='+str(torch.cuda.is_initialized()),flush=True)
'''
        print('phase=cpu_import_config_probe started_at='+now(),flush=True)
        subprocess.run([py,'-u','-c',probe,str(root)],check=True)
        subprocess.run([py,'-m','pip','freeze','--all'],stdout=(root/'pip-freeze-all.txt').open('x'),check=True)
        state.update(status='complete',finished_at=now(),cpu_import_compatibility_sha256=sha(root/'cpu-import-compatibility.json'),
                     installed_artifacts_sha256=sha(root/'installed-artifacts.json'),pip_freeze_sha256=sha(root/'pip-freeze-all.txt'))
    except BaseException:
        state.update(status='failed',stopped_at=now(),error=traceback.format_exc());raise
    finally:
        save();print('finished_at='+state.get('finished_at',state.get('stopped_at',now()))+' status='+state['status'],flush=True)


if __name__=='__main__':main()
