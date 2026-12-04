"""Eight minimal protocol diagnostics; final semantic gates are deliberately separate."""
import argparse
import hashlib
import json
from pathlib import Path

def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
SYSTEM='你是对话素材作者。只输出合法JSON。每轮必须是一对user、assistant；先写user再写assistant。开头交代可见事件，不假设未出现的历史。'


def prepare(out,source):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);raws=[json.loads(l) for l in Path(source).open(encoding='utf-8')]
    context=None;origin=None
    for raw in raws:
        try:body=json.loads(raw['raw_text'])
        except ValueError:continue
        pairs=body.get('turns')
        if isinstance(pairs,list) and len(pairs)==2 and all(isinstance(p,dict) and set(p)=={'user','assistant'} for p in pairs) and '接力赛' in pairs[0]['user']:
            context=[{'user':p['user'],'assistant':p['assistant']} for p in pairs];origin=raw;break
    if context is None:raise ValueError('real two-round relay context missing')
    # Inner examples explicitly preserve user-before-assistant insertion order.
    def skeleton(n):return json.dumps({'turns':[{'user':f'第{i}轮孩子发言','assistant':f'第{i}轮学习伙伴回应'} for i in range(1,n+1)]},ensure_ascii=False,separators=(',',':'))
    requests=[('whole3',3,'创作3轮完整对话。孩子在手工课忘带胶水，同桌也没有，接着讨论借用和下次提醒。只输出turns，恰好3对。结构：'+skeleton(3),None),
      ('whole5',5,'创作5轮完整对话。孩子借了图书，先说周五归还，后来发现借书单写的是周四；两人讨论怎样记住日期并礼貌归还。只输出turns，恰好5对。结构：'+skeleton(5),None),
      ('first_pair',1,'写这段对话的首轮。孩子今天借到一本故事书，想安排归还提醒。写孩子先开口、学习伙伴回应这一对。只输出turns，恰好1对。结构：'+skeleton(1),None),
      ('continue_pair',1,'下面是已经发生的2轮对话：'+json.dumps({'turns':context},ensure_ascii=False,separators=(',',':'))+'请在此后续写下一轮完整user和assistant，不重写前2轮。只输出新的turns，恰好1对。结构：'+skeleton(1),origin['job_id'])]
    jobs=[]
    for case,n,prompt,source_id in requests:
        input_hash=hashlib.sha256(canonical({'system':SYSTEM,'prompt':prompt}).encode()).hexdigest()
        for temp in (0,.8):
            code='0' if temp==0 else '08';jobs.append({'id':f'dialogue-minimal-{case}-t{code}-{input_hash[:20]}','task':'dialogue-minimal-'+case,
              'system':SYSTEM,'prompt':prompt,'max_new_tokens':1600,'temperature':temp,
              'metadata':{'input_sha256':input_hash,'diagnostic_case':case,'expected_pairs':n,'output_schema':'turns-only-user-first-v1',
                'temperature_pair_same_input':True,'source_job_id':source_id,'source_raw_sha256':hashlib.sha256(canonical(origin).encode()).hexdigest() if source_id else None,
                'semantic_review_required':True,'final_history_dependency_gate_unchanged':True}})
    with (out/'jobs.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for j in jobs:f.write(canonical(j)+'\n')
    manifest={'schema':'eight-minimal-dialogue-diagnostics-v1','jobs':8,'input_pairs':4,'temperatures':[0,.8],
      'source_raw':str(source),'source_raw_file_sha256':sha(source),'source_relay_job_id':origin['job_id'],
      'source_context_exact_pairs':context,'jobs_sha256':sha(out/'jobs.jsonl'),'inner_json_user_key_before_assistant':True,
      'limits':'prompt simplification changes multiple conditions relative to v4; no single-factor causal conclusion; no final training acceptance from structure alone',
      'training_ready':False,'full_generation_dispatched':False}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(canonical(manifest));return jobs

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--source',type=Path,default=Path('out/balanced-course-training-20261203/teacher-pilot-v4/classified-v2/dialogue.raw.jsonl'))
    a=p.parse_args();prepare(a.out,a.source)
