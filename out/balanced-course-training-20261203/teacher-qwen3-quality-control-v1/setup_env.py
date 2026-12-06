import pathlib,subprocess,sys,json,datetime
base=pathlib.Path('/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen3-quality-control-v1');env=base/'env';meta={'started_at':datetime.datetime.now().astimezone().isoformat(),'purpose':'isolated native Qwen3 offline teacher control, no student changes','status':'starting'}
try:
 if env.exists():raise FileExistsError(env)
 subprocess.run([sys.executable,'-m','venv','--system-site-packages',str(env)],check=True)
 subprocess.run([str(env/'bin/python'),'-m','pip','install','transformers==4.51.3','accelerate==1.1.1','safetensors==0.4.5','huggingface-hub==0.30.2','tokenizers==0.21.4'],check=True)
 with (base/'environment.freeze.txt').open('w') as f:subprocess.run([str(env/'bin/python'),'-m','pip','freeze'],stdout=f,check=True)
 subprocess.run([str(env/'bin/python'),'-c','import torch,transformers,tokenizers; print(torch.__version__,transformers.__version__,tokenizers.__version__); from transformers import Qwen3ForCausalLM; import inspect; print(inspect.signature(Qwen3ForCausalLM.forward))'],check=True)
 meta.update(status='complete',finished_at=datetime.datetime.now().astimezone().isoformat())
except BaseException as e:meta.update(status='failed',error=type(e).__name__+': '+str(e),finished_at=datetime.datetime.now().astimezone().isoformat());raise
finally:(base/'env-setup.meta.json').write_text(json.dumps(meta,indent=2)+'\n');print('finished_at='+meta['finished_at'],flush=True)
