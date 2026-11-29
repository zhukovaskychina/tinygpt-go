"""Offline, finite single-fact foundation data. Never used by Go inference."""
import argparse
import collections
import hashlib
import itertools
import json
from pathlib import Path

TOKENIZER='3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc'
PERSONA='8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888'
SEED=20261128
SPLITS=('train','dev','holdout')


def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(payload):return hashlib.sha256(payload).hexdigest()
def identity(value):return digest(canonical(value).encode())


def build_rows(seed=SEED):
    rank=lambda values,namespace:sorted(values,key=lambda v:identity([seed,namespace,v]))
    actors=rank([c+'兔' for c in '甲乙丙丁戊己庚辛'],'actors')
    objects=rank([c+'球' for c in '甲乙丙丁戊己庚辛'],'objects')
    places=rank([str(i)+'地' for i in range(8)],'places')
    data={task:{split:[] for split in SPLITS} for task in ('size','information')}
    assignment=dict(seed=seed,actors=actors,objects=objects,places=places,actor_places={},size_pairs={})

    def add(task,split,spec,fact,world,a,b,negative,answer):
        parent=identity([task,spec]);pid='single-'+task+'-'+parent[:20]
        query=a+('不在' if negative else '在')+b+'吗？' if task=='information' else a+'比'+b+'大吗？'
        rules=['每个人只能在一个地方。'] if task=='information' else []
        question='请根据已知信息回答。'+''.join(rules)+fact+query
        row=dict(id='sf-'+task+'-'+identity([parent,world,a,b,negative])[:24],task=task,difficulty='basic',
                 category=task+'-single-fact',curriculum_step=1,constraint_count=1,split=split,answer_format='direct',
                 question=question,answer=answer,messages=[dict(role='user',content=question),dict(role='assistant',content='答案：'+answer+'。')],
                 facts=[fact],rules=rules,support=[] if answer=='无法确定' else [fact],
                 support_fact_count=None if answer=='无法确定' else 1,query_subject=a,query_object=b,question_negated=negative,
                 counterfactual_group=parent,parent_id=pid,semantic_scene=world,fact_scene=world,root_semantic_scene=world,root_source_world=world,
                 parent_semantic_scene=canonical(['single-fact-parent',task,spec]),
                 source='Locally generated single-fact foundation; not official bAbI',source_version='single-fact-v1',
                 origin_kind='synthetic-single-fact-foundation',source_origin=dict(kind='locally-generated',seed=seed),
                 license='Locally generated for this project',template=0,template_family='single-fact-v1')
        if task=='size':row['proof_depth']=None if answer=='无法确定' else 1
        data[task][split].append(row)

    for i,actor in enumerate(actors):
        rotated=places[i:]+places[:i]
        partition=dict(train=rotated[:4],dev=rotated[4:6],holdout=rotated[6:])
        assignment['actor_places'][actor]=partition
        for split,locations in partition.items():
            for offset in range(0,len(locations),2):
                a,b=locations[offset:offset+2];spec=[actor,[a,b]]
                for allowed in ([a],[b],[a,b]):
                    fact=actor+('在'+allowed[0] if len(allowed)==1 else '只能在'+allowed[0]+'或'+allowed[1])+'。'
                    world=canonical(['information-open',{actor:dict(allowed=sorted(allowed),excluded=[])}])
                    for query_place in (a,b):
                        base=None if len(allowed)==2 else allowed[0]==query_place
                        for negative in (False,True):
                            answer='无法确定' if base is None else '是' if base!=negative else '否'
                            add('information',split,spec,fact,world,actor,query_place,negative,answer)

    pair=lambda a,b:tuple(sorted((a,b)))
    all_pairs=set(itertools.combinations(sorted(objects),2))
    dev={pair(objects[a],objects[b]) for a,b in ((0,1),(2,3),(4,5),(6,7))}
    held={pair(objects[a],objects[b]) for a,b in ((0,2),(1,3),(4,6),(5,7))}
    pools=dict(train=all_pairs-dev-held,dev=dev,holdout=held)
    for split,pool in pools.items():
        assignment['size_pairs'][split]=[list(p) for p in sorted(pool)]
        for a,b in sorted(pool):
            choices=[p for p in pool if not set(p)&{a,b}]
            if not choices:raise ValueError('no disjoint same-fold unknown world')
            c,d=rank(choices,['unknown-pair',a,b])[0]
            if int(identity([seed,'unknown-orientation',a,b]),16)%2:c,d=d,c
            spec=[[a,b],[c,d]]
            for greater,lesser in ((a,b),(b,a),(c,d)):
                world=canonical(['size',[[greater,lesser]]]);fact=greater+'比'+lesser+'大。'
                for qa,qb in ((a,b),(b,a)):
                    answer='是' if (qa,qb)==(greater,lesser) else '否' if (qb,qa)==(greater,lesser) else '无法确定'
                    add('size',split,spec,fact,world,qa,qb,False,answer)

    # Union actual semantic worlds shared by parents, across ALL folds. A
    # cross-fold collision must remain visible rather than being namespaced away.
    for task,folds in data.items():
        rows=[r for rs in folds.values() for r in rs];parent={r['parent_id']:r['parent_id'] for r in rows}
        def find(p):
            while parent[p]!=p:parent[p]=parent[parent[p]];p=parent[p]
            return p
        owners={}
        for r in rows:
            if r['semantic_scene'] in owners:
                left,right=find(r['parent_id']),find(owners[r['semantic_scene']]);parent[max(left,right)]=min(left,right)
            else:owners[r['semantic_scene']]=r['parent_id']
        members=collections.defaultdict(list)
        for p in parent:members[find(p)].append(p)
        for r in rows:
            r['group']=identity([task,sorted(members[find(r['parent_id'])])]);r['scene_group']=r['group'];r['source_story_group']=r['group']
        seen={key:set() for key in ('question','semantic_scene','group','parent_id')}
        for split,rs in folds.items():
            for key in seen:
                values={r[key] for r in rs}
                if seen[key]&values:raise ValueError('cross-fold collision: '+key)
                seen[key]|=values
    return data,assignment


def prepare(out):
    if out.exists():raise FileExistsError('preserve existing single-fact package')
    cp_path=Path('out/reasoning-4k.json');cp_bytes=cp_path.read_bytes()
    if digest(cp_bytes)!=TOKENIZER:raise ValueError('fixed tokenizer/init checkpoint changed')
    cp=json.loads(cp_bytes);vocab=set(cp['vocabulary'])
    if len(vocab)!=647 or cp.get('byte_fallback',False):raise ValueError('fixed649 direct-character tokenizer required')
    persona_path=Path('data/babi-zh-stage12/v5-counterfactual/persona.json');persona_bytes=persona_path.read_bytes()
    if digest(persona_bytes)!=PERSONA:raise ValueError('persona changed')
    persona=json.loads(persona_bytes)
    prefix=f"角色：我叫{persona['name']}，在{persona['city']}上小学{persona['grade']}。我爸爸叫{persona['father']}。\n"
    data,assignment=build_rows();payloads={};files={}
    for task,folds in data.items():
        for split,rows in folds.items():
            expected=120 if task=='size' and split=='train' else 24 if task=='size' else 192 if split=='train' else 96
            if len(rows)!=expected or len({r['id'] for r in rows})!=expected or len({r['question'] for r in rows})!=expected:
                raise ValueError('row geometry/duplicate prompt')
            if collections.Counter(r['answer'] for r in rows)!=dict.fromkeys(('是','否','无法确定'),expected//3):raise ValueError('class balance changed')
            lengths=[];generation=[]
            for r in rows:
                target=r['messages'][1]['content'];text=prefix+'问：'+r['question']+'\n答：'+target+'\n'
                if set(text)-vocab:raise ValueError('OOV characters: '+''.join(sorted(set(text)-vocab)))
                lengths.append(len(text)+1);generation.append(len(target)+1)
            if max(lengths)>4096 or max(generation)>32:raise ValueError('input/output limit')
            payload=(''.join(canonical(r)+'\n' for r in rows)).encode();relative=f'{task}/{split}.direct.jsonl'
            parent_counts=collections.Counter(r['counterfactual_group'] for r in rows)
            group_counts=collections.Counter(r['group'] for r in rows)
            files[relative]=dict(sha256=digest(payload),rows=len(rows),task=task,split=split,format='direct',
                parent_ids=sorted({r['parent_id'] for r in rows}),counterfactual_group_counts=dict(parent_counts),connected_group_counts=dict(group_counts),
                query_groups=len({(r['counterfactual_group'],r['query_subject'],r['query_object'],r['question_negated']) for r in rows}),
                world_groups=len({(r['counterfactual_group'],r['semantic_scene']) for r in rows}),distinct_worlds=len({r['semantic_scene'] for r in rows}),
                max_training_input_tokens=max(lengths),max_gold_generation_tokens=max(generation),
                maximum_connected_row_fraction=max(group_counts.values())/len(rows))
            payloads[relative]=payload
    files['persona.json']=dict(sha256=PERSONA);payloads['persona.json']=persona_bytes
    assigned=(canonical(assignment)+'\n').encode();files['assignment.json']=dict(sha256=digest(assigned));payloads['assignment.json']=assigned
    manifest=dict(version=1,kind='synthetic single-fact foundation, NOT official bAbI',seed=SEED,unique_logical_questions=552,
        vocabulary_checkpoint=str(cp_path),vocabulary_checkpoint_sha256=TOKENIZER,vocab_size=649,context_limit=4096,
        generator_sha256=digest(Path(__file__).read_bytes()),files=files,
        scope='size single-edge direction/evidence absence; information one exclusive-place assertion or two candidates; no distractors, no multi-hop',
        blind_status='internal folds only; global previous training-world/alias exclusion not established, never call new global blind test',
        variants='none; future finite variants require all-fold world/question audit and whole-family rejection on collision')
    payloads['manifest.json']=(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    payloads['README.md']=('''# 单事实基础课程 v1

本地合成，非官方bAbI。只有一个事实；两任务均direct答案，不提供gold步骤。
训练/开发/内部留出：大小120/24/24，信息192/96/96，合计552唯一问题。
所有父组完整；大小world被不同查询父组复用，实际DSU组件及最大占比见manifest，父组不是独立场景。
源码及固定seed确定赋名/划分；assignment.json保存全部分配。首版没有额外变体。
内部fold世界/问题隔离，不代表排除过初始化及历史训练；不得宣称新全局盲测。
size可由单边端点缺席+方向100%求解，这是课程范围，不代替原多事实拓扑任务。
information可用粗已知/候选句式得到2/3，需看同查询反事实及完整父组。
649固定词表、最大4096、生成32；独立审计前不训练，暂不生成留出预测。
规则仅离线造数/判分，运行时答案仍由Go神经模型生成。
''').encode()
    out.mkdir(parents=True)
    for relative,payload in payloads.items():
        path=out/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(payload)
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    result=prepare(args.out);print(json.dumps(dict(unique_questions=result['unique_logical_questions'],files={p:{k:v for k,v in e.items() if k in ('rows','distinct_worlds','max_training_input_tokens','maximum_connected_row_fraction')} for p,e in result['files'].items()}),ensure_ascii=False))
