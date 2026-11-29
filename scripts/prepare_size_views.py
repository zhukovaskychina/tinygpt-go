"""Finite training surface views of existing logical cases, offline only."""
import argparse
import collections
import copy
import hashlib
import json
from pathlib import Path

SOURCE='a4c8d06f3b94523239ee96616d840759642438ee8b392cd641d3ed8e81e68839'
TOKENIZER='3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc'
INITIAL='276578daa4f9310b7c9c055b377bae5daa4f98f9953153b8bfb445ad352d37d8'
HEADER='请根据已知信息回答。'


def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(payload):return hashlib.sha256(payload).hexdigest()


def make_views(rows):
    output=[]
    for base in rows:
        if base['task']!='size' or base['answer_format']!='direct' or len(base['facts'])!=1 or base['question_negated'] is not False:
            raise ValueError('single-edge size direct source required')
        fact=base['facts'][0];query=base['query_subject']+'比'+base['query_object']+'大吗？'
        if base['question']!=HEADER+fact+query or base['messages']!=[dict(role='user',content=base['question']),dict(role='assistant',content='答案：'+base['answer']+'。')]:
            raise ValueError('source frame/protocol mismatch')
        frames=[base['question'],'已知：'+fact+'问：'+query,'问：'+query+'已知：'+fact]
        for index,frame in enumerate(frames):
            for prefix in (False,True):
                view=2*index+int(prefix);row=copy.deepcopy(base)
                row.update(id=base['id']+f'-view-{view}',source_logical_id=base['id'],source_question=base['question'],
                    surface_view=view,origin_kind='finite-surface-view-of-single-fact-v1',
                    question=(HEADER if prefix else '')+frame)
                row['messages'][0]['content']=row['question'];output.append(row)
    return output


def prepare(out):
    if out.exists():raise FileExistsError('preserve existing surface package')
    source=Path('data/reasoning-single-fact/v1');source_bytes=(source/'manifest.json').read_bytes()
    if digest(source_bytes)!=SOURCE:raise ValueError('frozen source manifest changed')
    old=json.loads(source_bytes);cp_bytes=Path('out/reasoning-4k.json').read_bytes()
    if digest(cp_bytes)!=TOKENIZER:raise ValueError('fixed tokenizer reference changed')
    cp=json.loads(cp_bytes);vocab=set(cp['vocabulary'])
    if cp.get('byte_fallback',False) or len(vocab)!=647:raise ValueError('fixed649 character mode required')
    initial=Path('out/reasoning-expansion/single-fact-v1/size/size-direct-s42/step001500.json')
    if digest(initial.read_bytes())!=INITIAL:raise ValueError('declared source weights changed')
    persona_bytes=(source/'persona.json').read_bytes()
    if digest(persona_bytes)!=old['files']['persona.json']['sha256']:raise ValueError('source persona changed')
    p=json.loads(persona_bytes);prefix=f"角色：我叫{p['name']}，在{p['city']}上小学{p['grade']}。我爸爸叫{p['father']}。\n"
    payloads={};files={};folds={}
    for split in ('train','dev','holdout'):
        relative=f'size/{split}.direct.jsonl';raw=(source/relative).read_bytes()
        if digest(raw)!=old['files'][relative]['sha256']:raise ValueError('source rows changed')
        base=[json.loads(line) for line in raw.decode('utf-8').splitlines() if line.strip()]
        rows=make_views(base) if split=='train' else base
        payload=(''.join(canonical(row)+'\n' for row in rows)).encode() if split=='train' else raw
        n=720 if split=='train' else 24;factor=6 if split=='train' else 1;logical=120 if split=='train' else 24
        if len(rows)!=n or len({r['id'] for r in rows})!=n or len({r['question'] for r in rows})!=n or collections.Counter(r['answer'] for r in rows)!=dict.fromkeys(('是','否','无法确定'),n//3):raise ValueError('view geometry/class balance')
        cohorts=collections.Counter(r.get('source_logical_id',r['id']) for r in rows)
        if len(cohorts)!=logical or set(cohorts.values())!={factor}:raise ValueError('incomplete logical view family')
        lengths=[];generation=[]
        for row in rows:
            target=row['messages'][1]['content'];text=prefix+'问：'+row['question']+'\n答：'+target+'\n'
            if set(text)-vocab:raise ValueError('OOV: '+''.join(sorted(set(text)-vocab)))
            lengths.append(len(text)+1);generation.append(len(target)+1)
        if max(lengths)>4096 or max(generation)>32:raise ValueError('context/generation budget')
        files[relative]=dict(sha256=digest(payload),task='size',split=split,format='direct',rows=n,logical_questions=logical,
            surface_views_per_logical=factor,logical_id_counts=dict(cohorts),
            parent_ids=sorted({r['parent_id'] for r in rows}),
            counterfactual_group_counts=dict(collections.Counter(r['counterfactual_group'] for r in rows)),
            connected_group_counts=dict(collections.Counter(r['group'] for r in rows)),
            query_groups=len({(r['counterfactual_group'],r['query_subject'],r['query_object'],r['question_negated']) for r in rows}),
            query_cohort_rows=3*factor,
            world_groups=len({(r['counterfactual_group'],r['semantic_scene']) for r in rows}),world_cohort_rows=2*factor,
            distinct_worlds=len({r['semantic_scene'] for r in rows}),max_training_input_tokens=max(lengths),max_gold_generation_tokens=max(generation))
        payloads[relative]=payload;folds[split]=rows
    for field in ('source_logical_id','semantic_scene','question','group','parent_id'):
        prior=set()
        for rows in folds.values():
            values={r.get(field,r['id']) if field=='source_logical_id' else r[field] for r in rows}
            if prior&values:raise ValueError('cross-fold collision: '+field)
            prior|=values
    files['persona.json']=dict(sha256=digest(persona_bytes));payloads['persona.json']=persona_bytes
    assignment=(source/'assignment.json').read_bytes();files['source-assignment.json']=dict(sha256=digest(assignment));payloads['source-assignment.json']=assignment
    manifest=dict(version=1,kind='finite surface views of single-fact size only',source_manifest_sha256=SOURCE,
        source_files={key:entry['sha256'] for key,entry in old['files'].items() if key.startswith('size/') or key=='persona.json'},
        generator_sha256=digest(Path(__file__).read_bytes()),initial_checkpoint=str(initial),initial_checkpoint_sha256=INITIAL,
        vocabulary_checkpoint_sha256=TOKENIZER,vocab_size=649,context_limit=4096,training_views=720,training_logical_questions=120,
        total_unique_logical_questions=168,files=files,
        view_policy='3 literal frames x 0/1 fixed instruction prefix; no names/facts/labels/folds changed; development/holdout byte copies',
        blind_status='internal existing development course only; no historical exclusion established; no held predictions')
    payloads['manifest.json']=(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    payloads['README.md']=('''# 大小单事实有限题面视图

训练720行只对应原120逻辑题、40事实世界，不是720独立场景。
每题3种固定表达（原题、已知后问、先问后已知），各加0/1次原指令前缀。
事实、查询语义、标签和源父组/DSU均不变；没有别名或重命名。
开发24题和内部留出24题是原文件逐字节副本，仍各只有1个来源连通组。
source_logical_id保存原题ID；训练必须报告6视图全对的逻辑题数。
实际唯一逻辑问题共168题，与原包重叠，不能累加成新推理样本量。
649固定词表/4K上限，direct贪心32。独立审计后才训练，留出暂不推理。
所有规则只离线造数据和评分；Go模型运行时没有题面解析器或答案路由。
''').encode()
    out.mkdir(parents=True)
    for relative,payload in payloads.items():
        path=out/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(payload)
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True,type=Path);args=parser.parse_args()
    m=prepare(args.out);print(json.dumps({p:{k:v for k,v in e.items() if k in ('rows','logical_questions','max_training_input_tokens','distinct_worlds','connected_group_counts')} for p,e in m['files'].items()},ensure_ascii=False))
