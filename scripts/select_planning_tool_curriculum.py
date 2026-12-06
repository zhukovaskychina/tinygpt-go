"""Bounded, explicit tool curriculum selection. No globbing or implicit replay."""
import argparse
from collections import Counter,defaultdict
import hashlib
import heapq
import json
from pathlib import Path
from validate_planning_tools import assess as assess_base
from validate_goal_planning_tools import assess as assess_goal
from validate_planning_tools_boundary import assess as assess_boundary

def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
TAGS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')


def select(config,out,minimum=6000,maximum=10000):
    cfg=json.loads(Path(config).read_text(encoding='utf-8'));out=Path(out);out.mkdir(parents=True,exist_ok=False);chosen=[];source_meta=[];selected=Counter();available=Counter()
    for source_index,s in enumerate(cfg['sources']):
        folder=Path(s['path']);manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'));report=json.loads((folder/'independent-validation.json').read_text(encoding='utf-8'))
        if report['source_manifest_sha256']!=sha(folder/'manifest.json'):raise ValueError('independent source report drift')
        data=folder/'train.jsonl'
        if sha(data)!=manifest['files']['train.jsonl']:raise ValueError('source train drift')
        worlds={}
        if s['type']!='goal':
            for line in (folder/'train.worlds.jsonl').open(encoding='utf-8'):
                world=json.loads(line);worlds[world['world_id']]=world
        queues=defaultdict(list)
        for number,line in enumerate(data.open(encoding='utf-8'),1):
            r=json.loads(line);family=r['family'];available[s['name']+':'+family]+=1
            limit=s.get('quota',{}).get(family,0) if not s.get('all') else None
            if limit==0:continue
            key=int(digest('planning-tool-selection-v1:'+r['id']),16);entry=(-key,r['id'],number,r)
            if limit is None:queues[family].append(entry)
            elif len(queues[family])<limit:heapq.heappush(queues[family],entry)
            elif key < -queues[family][0][0]:heapq.heapreplace(queues[family],entry)
        for family,limit in s.get('quota',{}).items():
            if len(queues[family])!=limit:raise ValueError('quota unavailable '+s['name']+':'+family)
        for family,items in queues.items():
            for _,rid,line_number,r in items:
                if r.get('split')!='train' or any(t in m['content'] for m in r['messages']+r['wire_messages'] for t in TAGS):raise ValueError('bad split or task tag anywhere')
                world=worlds.get(r['source_document_id'])
                checked=assess_goal(r) if s['type']=='goal' else (assess_base(r,world) if s['type']=='base' else assess_boundary(r,world))
                if not checked['metrics']['full_chain']:raise ValueError('fresh selected-row oracle failed '+rid)
                chosen.append((digest('interleave:'+rid),r,{'id':rid,'source_index':source_index,'source_line':line_number,'source_row_sha256':digest(r),'world':world}))
                selected[s['name']+':'+family]+=1
        source_meta.append({'name':s['name'],'type':s['type'],'path':str(folder),'manifest_sha256':sha(folder/'manifest.json'),'train_sha256':sha(data),'independent_validation_sha256':sha(folder/'independent-validation.json')})
    if not minimum<=len(chosen)<=maximum:raise ValueError('selected tool count outside 6000..10000 contract')
    ids=set();contexts=set();fact_counts=Counter();parent_counts=Counter();chars=Counter();schema_chars=0
    with (out/'train.candidate.jsonl').open('x',encoding='utf-8',newline='\n') as f,(out/'selection.ledger.jsonl').open('x',encoding='utf-8',newline='\n') as ledger,(out/'selected.worlds.jsonl').open('x',encoding='utf-8',newline='\n') as w:
        for _,r,origin in sorted(chosen,key=lambda x:x[0]):
            if r['id'] in ids or digest(r['messages']) in contexts:raise ValueError('duplicate selected row/content')
            ids.add(r['id']);contexts.add(digest(r['messages']));fact_counts[r['fact_id']]+=1;parent_counts[r.get('parent_source_document_id',r['source_document_id'])]+=1
            schema_chars+=len(r['wire_messages'][0]['content'])
            chars['wire_user_assistant_excluding_schema']+=sum(len(m['content']) for m in r['wire_messages'] if m['role'] in ('user','assistant'))
            chars['adapter_with_schema_carriers']+=sum(len(m['content']) for m in r['messages'])
            f.write(dumps(r)+'\n');world=origin.pop('world');ledger.write(dumps(origin)+'\n');w.write(dumps({'id':r['id'],'source_index':origin['source_index'],'source_world':world})+'\n')
    result={'schema':'selected-planning-tools-candidate-v1','rows':len(chosen),'selected_by_source_family':dict(selected),'available_by_source_family':dict(available),
      'sources':source_meta,'config_sha256':sha(config),'task_tags_anywhere':0,'selected_row_duplicate_count':0,
      'fact_occurrence_histogram':dict(Counter(fact_counts.values())),'parent_source_document_occurrence_histogram':dict(Counter(parent_counts.values())),
      'content_characters':dict(chars),'schema_context_characters':schema_chars,'loss_share':.04,
      'loss_share_scope':'proposal for the overall comprehensive recipe; this selector does not implement training or repeat rows',
      'exposure':'each selected row appears once; all boundary rows retained; global trainer must use finite queues and record row/parent-fact epochs',
      'training_ready':False,'deployment':False,'model_evaluated':False,'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()}}
    (out/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(dumps(result));return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();select(a.config,a.out)
