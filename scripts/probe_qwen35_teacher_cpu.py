"""Public tokenizer/config download and native template/loading-gate CPU probe.

Never instantiates a model, requests CUDA, or sends any corpus to an API.
"""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    root=Path(__file__).resolve().parent;started=datetime.now().astimezone().isoformat()
    print('cpu_tokenizer_probe_started_at='+started+' pid='+str(os.getpid()),flush=True)
    expected=json.loads((root/'expected-model.json').read_text())
    allowed={'config.json','chat_template.jinja','tokenizer.json','tokenizer_config.json','vocab.json','merges.txt'}
    entries=[x for x in expected['files'] if x['Path'] in allowed]
    assert len(entries)==6
    from modelscope.hub.snapshot_download import snapshot_download
    snapshot_download('Qwen/Qwen3.5-9B',revision='master',cache_dir=str(root/'cpu-tokenizer-cache'),
                      local_dir=str(root/'cpu-reference-tokenizer'),allow_patterns=sorted(allowed))
    for x in entries:assert sha(root/'cpu-reference-tokenizer'/x['Path'])==x['Sha256']
    probe=r'''
import hashlib,json,sys
from pathlib import Path
from types import SimpleNamespace
import torch,transformers
from transformers import AutoConfig,AutoTokenizer,GenerationConfig
from transformers.utils.loading_report import LoadStateDictInfo
root=Path(sys.argv[1]);runtime=root/'runtime-snapshot-v2'
assert not torch.cuda.is_initialized()
m=json.loads((runtime/'snapshot.manifest.json').read_text())
for n,h in m['source_files_sha256'].items():assert hashlib.sha256((runtime/n).read_bytes()).hexdigest()==h
sys.path.insert(0,str(runtime))
from teacher_course_worker import effective_eos_token_ids,teacher_generation_contract,verify_native_text_loading_info
cfg=AutoConfig.from_pretrained(root/'cpu-reference-tokenizer',local_files_only=True,trust_remote_code=False)
tok=AutoTokenizer.from_pretrained(root/'cpu-reference-tokenizer',local_files_only=True,trust_remote_code=False,padding_side='left')
model=SimpleNamespace(config=cfg.text_config,generation_config=GenerationConfig.from_model_config(cfg.text_config))
messages=[dict(role='system',content='你是文字助手。'),dict(role='user',content='你好。')]
rendered={}
for enabled in [False,True]:
 contract=teacher_generation_contract(model,enabled)
 rendered[str(enabled)]=tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,**contract['chat_template_kwargs'])
assert rendered['False'].endswith('<think>\n\n</think>\n\n')
assert rendered['True'].endswith('<think>\n')
ids=effective_eos_token_ids(model,tok)
assert ids==[248044,248046]
info=LoadStateDictInfo(missing_keys=set(),unexpected_keys=set(),mismatched_keys=set(),error_msgs=[],conversion_errors={})
gate=verify_native_text_loading_info(info.to_dict())
info.missing_keys={'model.layers.0.self_attn.q_proj.weight'}
try:verify_native_text_loading_info(info.to_dict())
except ValueError:missing_rejected=True
else:raise AssertionError('missing text weights were accepted')
assert not torch.cuda.is_initialized()
result=dict(transformers=transformers.__version__,torch=torch.__version__,started_at=sys.argv[2],
 tokenizer_class=type(tok).__name__,native_generation_eos=model.generation_config.eos_token_id,tokenizer_eos=tok.eos_token_id,pad_id=tok.pad_token_id,
 special_token_ids={x:tok.convert_tokens_to_ids(x) for x in ['<|endoftext|>','<|im_start|>','<|im_end|>','<think>','</think>']},
 effective_eos_token_ids=ids,native_rendered_prompts=rendered,
 native_rendered_prompt_ids={k:tok(v).input_ids for k,v in rendered.items()},
 actual_framework_empty_loading_info_pass=gate,actual_framework_missing_text_rejected=missing_rejected,
 source_snapshot_sha256=m['source_files_sha256'],cuda_initialized=torch.cuda.is_initialized(),model_instantiated=False,model_weights_loaded=False,
 teacher_quality_calibrated=False,deployment=False)
(root/'cpu-tokenizer-template-compatibility.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print('cpu_template_verified tokenizer='+type(tok).__name__+' effective_eos='+str(ids)+' cuda_initialized='+str(torch.cuda.is_initialized()),flush=True)
'''
    subprocess.run([str(root/'env/bin/python'),'-u','-c',probe,str(root),started],check=True)
    print('finished_at='+datetime.now().astimezone().isoformat()+' model_weights_loaded=false cuda_model_loaded=false',flush=True)


if __name__=='__main__':main()
