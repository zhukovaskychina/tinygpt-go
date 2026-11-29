"""Offline complete size triads; no model execution or runtime solving."""
import argparse
import collections
import copy
import itertools
import json
from pathlib import Path
import prepare_babi_zh_stage12 as p
import prepare_babi_counterfactual as c


def construct_worlds(facts,a,b,depth,key,accept=lambda worlds:True,max_candidates=256):
    if depth not in (1,2) or max_candidates<1:raise ValueError('Invalid course/search budget')
    # Fresh helper nodes keep the retained source distractors disconnected.
    # All states are explicit name permutations of the very same topology.
    present={x for f in facts for x in (f.a,f.b)}|{a,b}
    nodes=[r+'球' for r in '甲乙丙丁戊己庚辛红蓝白黑东西春夏秋子石']
    helpers=sorted((x for x in nodes if x not in present),key=lambda x:p.sha(key+'/helper/'+x))
    distractors=[f for f in facts if f.a not in (a,b) and f.b not in (a,b)]
    swap=lambda name:b if name==a else a if name==b else name
    for candidates,choice in enumerate(itertools.permutations(helpers,4 if depth==1 else 6),1):
        if candidates>max_candidates:return None
        if depth==1:
            x,y,c1,d=choice
            known=[(x,a),(a,b),(b,y),(x,c1),(c1,d),(d,y)]
            other=d
        else:
            x,y,z,c1,d,e=choice
            known=[(x,a),(a,z),(z,b),(b,y),(x,c1),(c1,d),(d,e),(e,y)]
            other=e
        full=distractors+[p.Fact('edge',u,v) for u,v in known]
        reversed_world=[p.Fact('edge',swap(f.a),swap(f.b)) for f in full]
        swap_unknown=lambda name:other if name==b else b if name==other else name
        unknown_world=[p.Fact('edge',swap_unknown(f.a),swap_unknown(f.b)) for f in full]
        worlds=[sorted(world,key=lambda f:p.sha(key+'/order/'+f.text())) for world in (full,reversed_world,unknown_world)]
        for world in worlds:p.size_world(world)
        if len(p.shortest_path(worlds[0],a,b) or [])!=depth:raise ValueError('Known depth changed')
        if len(p.shortest_path(worlds[1],b,a) or [])!=depth:raise ValueError('Reverse depth changed')
        if p.shortest_path(worlds[2],a,b) or p.shortest_path(worlds[2],b,a):raise ValueError('Unknown became comparable')
        if accept(worlds):
            return worlds,dict(construction='same-topology equal branches with shared source and sink; name permutations only',
                               retained_source_facts=[f.text() for f in distractors],
                               helpers=list(choice),unknown_swap=[b,other],fact_count=len(full),examined_complete_candidates=candidates)
    return None


def lineage(row):
    return {row['semantic_scene'],row['root_semantic_scene'],row['root_source_world'],row['parent_semantic_scene'],*row['source_parent_worlds']}


def merge_components(outputs):
    parents={};owners={};source_splits={}
    def find(x):
        parents.setdefault(x,x)
        if parents[x]!=x:parents[x]=find(parents[x])
        return parents[x]
    for rows in outputs.values():
        for row in rows:
            origin=row['source_group'];find(origin)
            if source_splits.setdefault(origin,row['split'])!=row['split']:raise ValueError('Source group crosses splits')
            for world in lineage(row):
                if world in owners:
                    previous,split=owners[world]
                    if split!=row['split']:raise ValueError('Cross-split derived genealogy')
                    a,b=find(origin),find(previous)
                    if a!=b:parents[max(a,b)]=min(a,b)
                else:owners[world]=origin,row['split']
    members=collections.defaultdict(set)
    for value in parents:members[find(value)].add(value)
    for rows in outputs.values():
        for row in rows:
            row['group']=p.sha(p.canonical(sorted(members[find(row['source_group'])])))
            row['scene_group']=row['group']


def structural_baselines(rows):
    counts={key:collections.defaultdict(collections.Counter) for key in ('entity_count','text_length','endpoint_degrees','all_entity_degrees')}
    for row in rows:
        facts=c.facts_of(row);a,b=row['query_subject'],row['query_object']
        nodes={x for f in facts for x in (f.a,f.b)}
        degree=tuple(value for actor in (a,b) for value in (sum(f.b==actor for f in facts),sum(f.a==actor for f in facts)))
        all_degrees=tuple((actor,sum(f.b==actor for f in facts),sum(f.a==actor for f in facts)) for actor in sorted(nodes))
        for feature,value in (('entity_count',len(nodes)),('text_length',len(row['question'])),('endpoint_degrees',degree),('all_entity_degrees',all_degrees)):
            counts[feature][value][row['answer']]+=1
    return {feature:[sum(max(labels.values()) for labels in groups.values()),len(rows)] for feature,groups in counts.items()}


def make_rows(parent,source_cohort,worlds,trace):
    a,b=parent['query_subject'],parent['query_object'];rows=[]
    for index,facts in enumerate(worlds):
        for orientation,(x,y) in enumerate(((a,b),(b,a))):
            support=p.shortest_path(facts,x,y);answer='是'
            if support is None:support=p.shortest_path(facts,y,x);answer='否'
            if support is None:answer='无法确定'
            row=p.make_record(18,parent['source_story'],parent['source_question_line'],facts,x,y,answer,
                              parent['curriculum_step'],support or [],
                              dict(derived_from=parent['id']),derivation='derived-size-three-state-matched-fact-count')
            row.update(id=parent['id']+f'-three-{index}-{orientation}',parent_id=parent['id'],
                       counterfactual_group=p.sha('three-state/'+parent['counterfactual_group']),
                       source_counterfactual_group=parent['counterfactual_group'],source_group=parent['group'],
                       source_parent_worlds=sorted({r['semantic_scene'] for r in source_cohort}),
                       root_source_world=parent['root_source_world'],root_semantic_scene=parent['root_semantic_scene'],
                       parent_semantic_scene=parent['semantic_scene'],semantic_scene=p.size_world(facts),
                       split=parent['split'],variant=f'state-{index}-query-{orientation}',
                       source='bAbI-derived three-state size curriculum; not official benchmark questions',
                       derivation_trace=trace)
            if answer=='无法确定':
                row['proof_depth']=None
                row['depth_note']='Unknown has no finite affirmative or negative comparison path; curriculum_step refers to known sibling paths only'
            rows.append(row)
    return rows


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',default='data/babi-zh-stage12/v5-counterfactual')
    parser.add_argument('--out',default='data/babi-size-threeway/v4-topology')
    args=parser.parse_args();source=Path(args.source);out=Path(args.out)
    if out.exists() or out.resolve().is_relative_to(source.resolve()):raise ValueError('Preserve source/existing output')
    manifest_raw=(source/'manifest.json').read_bytes();manifest=json.loads(manifest_raw)
    old,old_sources=c.load_old(['data/reasoning','data/reasoning-expansion/v2','data/reasoning-expansion/probes-v3','data/reasoning-expansion/v3'])
    buckets={};owners={};source_splits={};questions=set();outputs={};stats={}
    for step,split in itertools.product((1,2),('train','dev','holdout')):
        name=f'symbolic/curriculum/size-step{step}.{split}.direct.jsonl';raw=(source/name).read_bytes()
        if p.sha(raw)!=manifest['files'][name]['sha256']:raise ValueError('Source SHA changed')
        rows=[json.loads(line) for line in raw.decode('utf-8').splitlines()]
        groups=collections.defaultdict(list)
        for row in rows:
            groups[row['counterfactual_group']].append(row)
            if source_splits.setdefault(row['group'],split)!=split:raise ValueError('V5 source group crosses splits')
            for world in c.lineage_worlds(row):
                if world in owners and owners[world]!=split:raise ValueError('Source genealogy crosses splits')
                owners[world]=split
        if any(len(values)!=4 for values in groups.values()):raise ValueError('Incomplete V5 source cohort')
        buckets[step,split]=groups
    for split,step in itertools.product(('train','dev','holdout'),(1,2)):
        groups=buckets[step,split];accepted=[];skipped=collections.Counter()
        for identity,cohort in sorted(groups.items(),key=lambda item:p.sha(item[0])):
            parent=min(cohort,key=lambda row:row['id']);a,b=parent['query_subject'],parent['query_object']
            def accept(worlds):
                keys={p.size_world(world) for world in worlds}
                if keys & old or any(world in owners and owners[world]!=split for world in keys):return False
                prompts={p.PREFIX+''.join(f.text() for f in world)+f'{x}比{y}大吗？'
                         for world in worlds for x,y in ((a,b),(b,a))}
                return len(prompts)==6 and not prompts & questions
            result=construct_worlds(c.facts_of(parent),a,b,step,identity,accept)
            if result is None:skipped[f'depth{step}/source-facts{len(parent["facts"])}']+=1;continue
            worlds,trace=result;rows=make_rows(parent,cohort,worlds,trace)
            for row in rows:
                for world in lineage(row):
                    if world in owners and owners[world]!=split:raise ValueError('New genealogy crosses splits')
                    owners[world]=split
                questions.add(row['question'])
            accepted.extend(rows)
        if len(accepted)<48:raise ValueError('Insufficient complete fresh parent cohorts')
        if c.question_bound(accepted)[0]*3!=len(accepted):raise ValueError('Query-only class shortcut')
        stem=f'size-step{step}.{split}';outputs[stem]=accepted
        stats[stem]=dict(rows=len(accepted),accepted_parents=len(accepted)//6,source_parents=len(groups),
                         skipped_parents=sum(skipped.values()),skipped_within_budget_by_source=dict(skipped),
                         source_by_fact_count=dict(collections.Counter(len(values[0]['facts']) for values in groups.values())),
                         labels=dict(collections.Counter(row['answer'] for row in accepted)))
    merge_components(outputs)
    allowed=set((source/'vocabulary.txt').read_text(encoding='utf-8'));files={}
    out.mkdir(parents=True)
    for stem,rows in outputs.items():
        stats[stem]['connected_groups']=len({row['group'] for row in rows})
        stats[stem]['largest_connected_group_rows']=max(collections.Counter(row['group'] for row in rows).values())
        stats[stem]['structural_majority_upper_bounds']=structural_baselines(rows)
        stats[stem]['facts_per_state']=dict(collections.Counter(len(row['facts']) for row in rows))
        for mode in ('direct','proof'):
            rendered=[p.with_messages(row,mode) for row in rows]
            if mode=='proof':
                for row in rendered:
                    if row['answer']=='无法确定':row['messages'][1]['content']='推导：已有信息不能确定；答案：无法确定。'
            if any(set(message['content'])-allowed for row in rendered for message in row['messages']):raise ValueError('OOV')
            name=f'curriculum/{stem}.{mode}.jsonl';raw=p.jsonl_bytes(rendered);path=out/name
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
            files[name]=dict(sha256=p.sha(raw),rows=len(rows),split=stem.split('.')[-1],format=mode)
    for name in ('vocabulary.txt','persona.json'):
        raw=(source/name).read_bytes();(out/name).write_bytes(raw);files[name]=dict(sha256=p.sha(raw),bytes=len(raw))
    record=dict(version='babi-size-threeway-v4-topology',source=str(source),source_manifest_sha256=p.sha(manifest_raw),
                script_sha256=p.sha(Path(__file__).read_bytes()),helper_sha256=p.sha(Path(c.__file__).read_bytes()),
                parent_builder_sha256=p.sha(Path(p.__file__).read_bytes()),old_sources_sha256=old_sources,
                construction='identical-topology equal branches with shared source/sink; parent supplies query and shared unrelated facts, not unchanged official answer',
                maximum_complete_graph_candidates_per_parent=256,
                buckets=stats,files=files,labels=['是','否','无法确定'],
                holdout_policy='V5 source-family descendants, not another independent test; no neural predictions used',
                training_performed=False,inference_used=False)
    (out/'manifest.json').write_text(json.dumps(record,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(stats,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
