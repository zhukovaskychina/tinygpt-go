"""Offline single-fact semantic contrast. No inference dependency."""
import argparse
import collections
import copy
import itertools
import json
from pathlib import Path
from prepare_single_fact import canonical, digest, identity, TOKENIZER, PERSONA

OLD=Path('data/reasoning-single-fact/v1')
OLD_MANIFEST='a4c8d06f3b94523239ee96616d840759642438ee8b392cd641d3ed8e81e68839'
SPLITS=('train','dev','holdout')

def old_rows(task,fold):
    return [json.loads(s) for s in (OLD/task/(fold+'.direct.jsonl')).read_text(encoding='utf-8').splitlines()]

def build_rows():
    if digest((OLD/'manifest.json').read_bytes())!=OLD_MANIFEST:raise ValueError('original package changed')
    a=json.loads((OLD/'assignment.json').read_text(encoding='utf-8'))
    data={t:{s:[] for s in SPLITS} for t in ('size','information')}
    data['size']['dev-shared']=[]
    templates={t:old_rows(t,'train')[0] for t in data}
    def add(task,fold,spec,fact,world,qa,qb,neg,gold,kind,group=None):
        template=copy.deepcopy(templates[task])
        parent=identity(['semantic-contrast',task,'dev' if fold=='dev-shared' else fold,spec])
        rules=['每个人只能在一个地方。'] if task=='information' else []
        query=qa+('不在' if neg else '在')+qb+'吗？' if task=='information' else qa+'比'+qb+'大吗？'
        question='请根据已知信息回答。'+''.join(rules)+fact+query
        template.update(id='sc-'+task+'-'+identity([world,qa,qb,neg])[:24],split='dev' if fold=='dev-shared' else fold,
            category='size-label-'+gold if task=='size' and fold=='train' else task+'-semantic-contrast',
            parent_id='sc-parent-'+parent[:24],counterfactual_group=parent,parent_semantic_scene=canonical(spec),
            question=question,answer=gold,messages=[dict(role='user',content=question),dict(role='assistant',content='答案：'+gold+'。')],
            facts=[fact],rules=rules,support=[] if gold=='无法确定' else [fact],support_fact_count=None if gold=='无法确定' else 1,
            query_subject=qa,query_object=qb,question_negated=neg,
            semantic_scene=world,fact_scene=world,root_semantic_scene=world,root_source_world=world,
            source_version='single-fact-semantic-v1',origin_kind='synthetic-single-fact-semantic-contrast',
            source='Local single-fact semantic contrast; not official bAbI',contrast_kind=kind,
            template_family='single-fact-semantic-v1')
        if task=='size':template['proof_depth']=None if gold=='无法确定' else 1
        # Each expanded pool is connected through its shared fact worlds.
        source_group=group or identity(['semantic-source',task,spec if task=='information' else a['size_pairs'][fold]])
        for k in ('group','scene_group','source_story_group'):template[k]=source_group
        data[task][fold].append(template)
    for fold in ('dev','holdout'):data['size'][fold]=old_rows('size',fold)
    for fold in ('train','dev-shared'):
        pairs=a['size_pairs']['train' if fold=='train' else 'dev']
        query_pairs=a['size_pairs']['train'] if fold=='train' else list(itertools.combinations(sorted(a['objects']),2))
        group=None if fold=='train' else data['size']['dev'][0]['group']
        for x,y in pairs:
            for greater,lesser in ((x,y),(y,x)):
                fact=greater+'比'+lesser+'大。';world=canonical(['size',[[greater,lesser]]])
                for qa0,qb0 in query_pairs:
                    for qa,qb in ((qa0,qb0),(qb0,qa0)):
                        shared=len({greater,lesser}&{qa,qb})
                        if fold=='dev-shared' and shared!=1:continue
                        gold='是' if (qa,qb)==(greater,lesser) else '否' if (qb,qa)==(greater,lesser) else '无法确定'
                        add('size',fold,sorted((qa,qb)),fact,world,qa,qb,False,gold,'shared-endpoint' if shared==1 else 'same-pair' if shared==2 else 'disjoint',group)
    for actor,folds in a['actor_places'].items():
        for fold,locations in folds.items():
            facts=[('in',[p]) for p in locations]+[('or',list(p)) for p in itertools.combinations(locations,2)]+[('not',[p]) for p in locations]
            for kind,values in facts:
                fact=actor+('在'+values[0] if kind=='in' else '不在'+values[0] if kind=='not' else '只能在'+values[0]+'或'+values[1])+'。'
                allowed=[] if kind=='not' else sorted(values);excluded=values if kind=='not' else []
                world=canonical(['information-open',{actor:dict(allowed=allowed,excluded=excluded)}])
                for place in a['places']:
                    base=(False if place in excluded else None) if kind=='not' else (place==values[0] if kind=='in' else None if place in values else False)
                    cohort=kind+('-inside' if place in values else '-outside')
                    for neg in (False,True):
                        gold='无法确定' if base is None else '是' if base!=neg else '否'
                        add('information',fold,[actor,locations],fact,world,actor,place,neg,gold,cohort)
    return data,a

def prepare(out):
    if out.exists():raise FileExistsError('preserve existing package')
    cp_bytes=Path('out/reasoning-4k.json').read_bytes()
    if digest(cp_bytes)!=TOKENIZER:raise ValueError('fixed tokenizer changed')
    vocab=set(json.loads(cp_bytes)['vocabulary'])
    persona_bytes=(OLD/'persona.json').read_bytes()
    if digest(persona_bytes)!=PERSONA:raise ValueError('persona changed')
    p=json.loads(persona_bytes)
    prefix=f"角色：我叫{p['name']}，在{p['city']}上小学{p['grade']}。我爸爸叫{p['father']}。\n"
    data,assignment=build_rows();payloads={};files={}
    for task,folds in data.items():
        for fold,rows in folds.items():
            relative=task+'/'+fold+'.direct.jsonl'
            payload=(OLD/relative).read_bytes() if task=='size' and fold in ('dev','holdout') else (''.join(canonical(r)+'\n' for r in rows)).encode()
            lengths=[];targets=[]
            for r in rows:
                target=r['messages'][1]['content']
                text=prefix+'问：'+r['question']+'\n答：'+target+'\n'
                if set(text)-vocab:raise ValueError('unknown characters')
                lengths.append(len(text)+1);targets.append(len(target)+1)
            counts=lambda fields:dict(collections.Counter(canonical([r[k] for k in fields]) for r in rows))
            files[relative]=dict(sha256=digest(payload),rows=len(rows),task=task,split='dev' if fold=='dev-shared' else fold,
                format='direct',auxiliary=fold=='dev-shared',class_counts=dict(collections.Counter(r['answer'] for r in rows)),
                category_counts=dict(collections.Counter(r['category'] for r in rows)),
                counterfactual_group_counts=dict(collections.Counter(r['counterfactual_group'] for r in rows)),
                connected_group_counts=dict(collections.Counter(r['group'] for r in rows)),
                query_counts=counts(('counterfactual_group','query_subject','query_object','question_negated')),
                world_counts=counts(('counterfactual_group','semantic_scene')),
                distinct_worlds=len({r['semantic_scene'] for r in rows}),
                max_training_input_tokens=max(lengths),max_gold_generation_tokens=max(targets))
            if max(lengths)>4096 or max(targets)>32:raise ValueError('length budget')
            payloads[relative]=payload
    for name,payload in (('persona.json',persona_bytes),('assignment.json',(canonical(assignment)+'\n').encode())):
        payloads[name]=payload;files[name]=dict(sha256=digest(payload))
    manifest=dict(version=1,kind='single-fact semantic contrast; locally generated, not official bAbI',files=files,
        original_manifest_sha256=OLD_MANIFEST,generator_sha256=digest(Path(__file__).read_bytes()),
        vocabulary_checkpoint_sha256=TOKENIZER,vocab_size=649,context_limit=4096,unique_questions=4912,
        sampling='Go uniformly samples categories, then rows. Size train uses one category per gold class; labels/categories never enter model inputs. Information one category.',
        selection='primary dev only, dev-shared auxiliary not used; no held predictions',
        blind_status='internal fact-world folds only; initialization and global historical world exclusion not established')
    payloads['manifest.json']=(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    payloads['README.md']=('''# 单事实语义对比 v1

纯离线合成，规则不进入Go运行时。仍只训练一步大小比较与信息不足。
大小训练1600（是40/否40/未知1520），按三个category均匀抽样，原始95%未知多数基线不作通过依据。
大小主开发24/内部留出24逐字复制A4；附加192共享端点未知题仅作公开诊断，不选模。
信息训练1792（576/576/640），开发/内部留出各640（192/192/256）。
同人事实地点沿用A4的4/2/2划分；每事实查询全部8个地点，查询字词重复不等于世界重复。
开放世界含未命名地点：不在A不能推出在B。候选外为否，问句否定翻转已知真假，保留未知。
只有4912唯一问题；大小1600训练共享40事实世界/1来源组件；信息每人fold共享一个来源组件。
未排除全部历史学习世界，不称全局盲测。原开发96和范围探针48是已公开的回归子集。
649词表、最大4096上下文、direct自由贪心32；采样标签元数据不进入输入。
留出不生成预测。生成后需独立枚举/分组/长度/来源审计通过再训练。
''').encode()
    out.mkdir(parents=True)
    for name,payload in payloads.items():
        path=out/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(payload)
    return manifest

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True)
    result=prepare(p.parse_args().out)
    print(json.dumps({k:{a:b for a,b in v.items() if a in ('rows','class_counts','distinct_worlds','max_training_input_tokens')} for k,v in result['files'].items()},ensure_ascii=False))
