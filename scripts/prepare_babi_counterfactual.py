"""Offline matched factual/query controls; all derived records are marked.

No model execution and no runtime answer selection. Original source is immutable.
"""
import argparse
import collections
import copy
import gzip
import json
import re
from pathlib import Path
import prepare_babi_zh_stage12 as p


def facts_of(row):
    facts=[]
    for text in row['facts']:
        if row['task']=='size':
            m=re.fullmatch(r'(.+)比(.+)大。',text)
            if not m:raise ValueError(text)
            facts.append(p.Fact('edge',m[1],m[2]))
        else:
            m=re.fullmatch(r'(.+?)只能在(.+)。',text)
            if m:facts.append(p.Fact('or',m[1],places=tuple(m[2].split('或'))));continue
            m=re.fullmatch(r'(.+?)(不在|在)(.+)。',text)
            if not m:raise ValueError(text)
            facts.append(p.Fact('not' if m[2]=='不在' else 'in',m[1],places=(m[3],)))
    return facts


def world_key(task,facts):
    if task=='size':return p.size_world(facts)
    states={}
    for f in facts:
        state=states.setdefault(f.a,dict(allowed=None,excluded=set()))
        if f.kind in ('in','or'):
            state['allowed']=set(f.places) if state['allowed'] is None else state['allowed'] & set(f.places)
        elif f.kind=='not':state['excluded'].update(f.places)
    for state in states.values():
        if state['allowed'] is not None:
            state['allowed']-=state['excluded']
            if not state['allowed']:raise ValueError('Contradictory static world')
            state['allowed']=sorted(state['allowed']);state['excluded']=[]
        else:state['excluded']=sorted(state['excluded'])
    return p.canonical(['information-open',states])


def load_root_scenes(path):
    """Use actual official current snapshots, never intersect whole histories."""
    roots={}
    with gzip.open(path,'rt',encoding='utf-8') as handle:
        for line in handle:
            row=json.loads(line)
            if row['source_split']!='official-train':raise ValueError('Reference must contain official training only')
            key=row['fact_scene'];semantic=world_key(row['task'],facts_of(row))
            if key in roots and roots[key]!=semantic:raise ValueError('Ambiguous closed/open root representation')
            roots[key]=semantic
    return roots


def root_scene(parent,roots):
    if parent['root_source_world'] not in roots:raise ValueError('Missing actual official root snapshot')
    return roots[parent['root_source_world']]


def lineage_worlds(row):
    return {row[key] for key in ('semantic_scene','fact_scene','root_source_world','root_semantic_scene','parent_semantic_scene')}


def counterfactuals(parent):
    original=facts_of(parent);a,b=parent['query_subject'],parent['query_object']
    step=parent['curriculum_step'];specs=[]
    if parent['task']=='size':
        swap=lambda name: b if name==a else a if name==b else name
        changed=[p.Fact('edge',swap(f.a),swap(f.b)) for f in original]
        for facts in (original,changed):
            for x,y in ((a,b),(b,a)):
                support=p.shortest_path(facts,x,y);label='是'
                if support is None:support=p.shortest_path(facts,y,x);label='否'
                if support is None or len(support)!=step:raise ValueError('Counterfactual lost genuine depth')
                specs.append((facts,x,y,False,label,support))
    else:
        alternatives=sorted((x for x in p.DOMAIN if x!=b),key=lambda x:p.sha(parent['id']+'/'+x))
        other,third=alternatives[:2]
        choices=lambda xs:tuple(sorted(xs,key=lambda x:p.sha(parent['id']+'/order/'+x)))
        if step==1:
            unknown=p.Fact('or',a,places=choices([b,other])) if int(p.sha(parent['id'])[:4],16)%2 else p.Fact('not',a,places=(third,))
            conditions=[[p.Fact('in',a,places=(b,))],[p.Fact('in',a,places=(other,))],[unknown]]
        else:
            conditions=[[p.Fact('or',a,places=choices([b,other])),p.Fact('not',a,places=(other,))],
                        [p.Fact('or',a,places=choices([b,other])),p.Fact('not',a,places=(b,))],
                        [p.Fact('or',a,places=choices([b,other,third])),p.Fact('not',a,places=(third,))]]
            if int(p.sha(parent['id'])[-4:],16)%2:
                conditions=[list(reversed(xs)) for xs in conditions]
        first=next((i for i,f in enumerate(original) if f.a==a),0)
        before=[f for i,f in enumerate(original) if i<first and f.a!=a]
        after=[f for i,f in enumerate(original) if i>=first and f.a!=a]
        for condition in conditions:
            facts=before+condition+after
            for query in (b,other):
                for negated in (False,True):
                    label=p.judge_info(facts,a,query,negated)
                    support=p.min_info_support(facts,a,query,negated,label) or []
                    specs.append((facts,a,query,negated,label,support))
    result=[]
    for i,(facts,x,y,negated,label,support) in enumerate(specs):
        row=p.make_record(parent['source_task'],parent['source_story'],parent['source_question_line'],
                          facts,x,y,label,step,support,
                          {'derived_from':parent['id'],'parent_official_origin':parent.get('source_origin')},
                          negated,derivation='derived-counterfactual-matched-controls')
        row.update(id=parent['id']+f'-cf{i:02}',parent_id=parent['id'],
                   counterfactual_group=p.sha('cf/'+parent['id']),split=parent['split'],
                   root_source_world=parent['root_source_world'],
                   group=p.sha('source-story/'+parent['source_story_group']))
        row['parent_semantic_scene']=world_key(parent['task'],original)
        if 'official_root_semantic_scene' in parent:
            row['root_semantic_scene']=parent['official_root_semantic_scene']
        elif parent['root_source_world']==parent['fact_scene']:
            row['root_semantic_scene']=row['parent_semantic_scene']
        else:raise ValueError('Derived parent requires its actual official root snapshot')
        row['scene_group']=row['group'];row['source_story_group']=parent['source_story_group']
        row['variant']=f'cf-{i}';row['input_changed']=row['question']!=parent['question']
        row['semantic_scene']=world_key(row['task'],facts)
        row['source']='bAbI-derived counterfactual curriculum; original source retained in parent'
        result.append(row)
    return result


def atomic_row(source):
    row=copy.deepcopy(source)
    mapping=({name:name[0] for name in p.OBJECTS.values()} if row['task']=='size' else
             {**{name:name[0] for name in p.PEOPLE.values()},
              **{name:str(i+1) for i,name in enumerate(p.PLACES.values())}})
    pattern=re.compile('|'.join(re.escape(name) for name in sorted(mapping,key=len,reverse=True)))
    replace=lambda text:pattern.sub(lambda match:mapping[match[0]],text)
    for key in ('question','query_subject','query_object'):
        row[key]=replace(row[key])
    for key in ('facts','support'):
        row[key]=[replace(text) for text in row[key]]
    row['original_symbolic_fact_scene']=row['fact_scene']
    row['semantic_scene']=world_key(row['task'],facts_of(row))
    row['fact_scene']=row['semantic_scene']
    row['encoding_scheme']='one-character entity aliases; diagnostic view'
    return row


def merge_related_groups(outputs):
    parent={};owner={}
    def find(x):
        parent.setdefault(x,x)
        if parent[x]!=x:parent[x]=find(parent[x])
        return parent[x]
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[max(a,b)]=min(a,b)
    for rows in outputs.values():
        for row in rows:
            story=row['source_story_group'];find(story)
            for world in lineage_worlds(row):
                if world in owner:union(story,owner[world])
                else:owner[world]=story
    members=collections.defaultdict(list);splits=collections.defaultdict(set)
    for story in parent:members[find(story)].append(story)
    for rows in outputs.values():
        for row in rows:splits[find(row['source_story_group'])].add(row['split'])
    if any(len(values)!=1 for values in splits.values()):raise ValueError('Connected genealogy crosses splits')
    for rows in outputs.values():
        for row in rows:
            row['group']=p.sha(p.canonical(sorted(members[find(row['source_story_group'])])))
            row['scene_group']=row['group']


def load_old(roots):
    worlds=set();sources={};seen=set()
    for root in roots:
        for path in sorted(Path(root).rglob('*.jsonl')):
            raw=path.read_bytes();sources[path.as_posix()]=p.sha(raw)
            for line in raw.decode('utf-8-sig').splitlines():
                if not line.strip():continue
                row=json.loads(line)
                if row.get('task') not in ('size','information'):continue
                texts=row.get('facts')
                if not texts:
                    texts=[part+'。' for part in row['question'].split('。') if '?' not in part and '？' not in part]
                    if row['task']=='size':texts=[s.strip() for s in texts if re.fullmatch(r'.+比.+大。',s.strip())]
                    else:texts=[s.strip() for s in texts if re.fullmatch(r'.+?(?:不在|在).+。',s.strip())]
                key=row['task'],tuple(sorted(texts))
                if key in seen or not texts:continue
                seen.add(key);worlds.add(world_key(row['task'],facts_of(dict(task=row['task'],facts=texts))))
    return worlds,sources


def question_bound(rows):
    groups=collections.defaultdict(collections.Counter)
    for r in rows:groups[r['query_subject'],r['query_object'],r['question_negated']][r['answer']]+=1
    return sum(max(v.values()) for v in groups.values()),len(rows)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',default='data/babi-zh-stage12/v2-global')
    parser.add_argument('--out',default='data/babi-zh-stage12/v5-counterfactual')
    parser.add_argument('--official-training-reference',default='data/babi-zh-stage12/v1/reference/official-train.zh.jsonl.gz')
    args=parser.parse_args();source=Path(args.source);out=Path(args.out)
    if out.exists() or out.resolve().is_relative_to(source.resolve()):raise ValueError('Preserve source/existing output')
    manifest_raw=(source/'manifest.json').read_bytes();manifest=json.loads(manifest_raw)
    reference=Path(args.official_training_reference);official_roots=load_root_scenes(reference)
    buckets={};owners={};old,sources=load_old(['data/reasoning','data/reasoning-expansion/v2','data/reasoning-expansion/probes-v3','data/reasoning-expansion/v3'])
    for task in ('size','information'):
        for step in (1,2):
            for split in ('train','dev','holdout'):
                stem=f'{task}-step{step}.{split}';name=f'curriculum/{stem}.direct.jsonl';raw=(source/name).read_bytes()
                if p.sha(raw)!=manifest['files'][name]['sha256']:raise ValueError('Source hash changed')
                rows=[json.loads(line) for line in raw.decode().splitlines()];buckets[stem]=rows
                for row in rows:
                    row['official_root_semantic_scene']=root_scene(row,official_roots)
                    for world in {world_key(task,facts_of(row)),row['fact_scene'],row['root_source_world'],row['official_root_semantic_scene']}:
                        if world in owners and owners[world]!=split:raise ValueError('Source world crosses splits')
                        owners[world]=split
    outputs={};stats={};seen_inputs=set()
    for split in ('train','dev','holdout'):
        for task in ('size','information'):
            for step in (1,2):
                stem=f'{task}-step{step}.{split}';parents=sorted(buckets[stem],key=lambda r:p.sha(r['id']))
                cap=(128 if task=='size' else 64) if split=='train' else (64 if task=='size' else 32)
                accepted=[];count=0;rejections=collections.Counter()
                for parent in parents:
                    rows=counterfactuals(parent)
                    worlds={w for r in rows for w in lineage_worlds(r)}
                    if {atomic_row(r)['semantic_scene'] for r in rows} & old:rejections['old_atomic_world']+=1;continue
                    if worlds & old:rejections['old_world']+=1;continue
                    if any(w in owners and owners[w]!=split for w in worlds):rejections['other_split_world']+=1;continue
                    questions={r['question'] for r in rows}
                    if len(questions)!=len(rows) or questions & seen_inputs:rejections['duplicate_input']+=1;continue
                    for world in worlds:owners[world]=split
                    seen_inputs.update(questions);accepted.extend(rows);count+=1
                    if count==cap:break
                if count<cap:raise ValueError(f'Insufficient fresh matched parents {stem}: {count}/{cap}, {dict(rejections)}')
                bound,total=question_bound(accepted)
                expected=2 if task=='size' else 3
                if bound*expected!=total:raise ValueError('Question-only shortcut introduced')
                outputs[stem]=accepted
                stats[stem]=dict(rows=len(accepted),parents=count,source_stories=len({r['source_story_group'] for r in accepted}),
                                labels=dict(collections.Counter(r['answer'] for r in accepted)),
                                question_only_upper_bound=[bound,total],rejected=dict(rejections))
    merge_related_groups(outputs)
    for stem,rows in outputs.items():stats[stem]['connected_groups']=len({r['group'] for r in rows})
    out.mkdir(parents=True);files={}
    allowed=set((source/'vocabulary.txt').read_text(encoding='utf-8'))
    for stem,rows in outputs.items():
        for encoding in ('symbolic','atomic'):
            view=rows if encoding=='symbolic' else [atomic_row(r) for r in rows]
            for mode in ('direct','proof'):
                name=f'{encoding}/curriculum/{stem}.{mode}.jsonl';rendered=[p.with_messages(r,mode) for r in view]
                if any(set(m['content'])-allowed for r in rendered for m in r['messages']):raise ValueError('OOV')
                raw=p.jsonl_bytes(rendered);path=out/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
                files[name]=dict(sha256=p.sha(raw),rows=len(rows),split=stem.split('.')[-1],format=mode,encoding=encoding)
    for name in ('vocabulary.txt','persona.json'):
        raw=(source/name).read_bytes();(out/name).write_bytes(raw);files[name]=dict(sha256=p.sha(raw),bytes=len(raw))
    report=dict(version='babi-counterfactual-v5',source=args.source,source_manifest_sha256=p.sha(manifest_raw),
                official_training_reference=str(reference),official_training_reference_sha256=p.sha(reference.read_bytes()),
                script_sha256=p.sha(Path(__file__).read_bytes()),parent_builder_sha256=p.sha(Path(p.__file__).read_bytes()),
                old_sources_sha256=sources,excluded_semantic_worlds=len(old),buckets=stats,files=files,
                policy='complete matched parent cohorts; inherited source story split; name-preserving logical world exclusion',
                size_labels='binary known comparisons; no claim about unknown size',
                information_depth='constraint_count vs actual minimum support remain separate; unknown support null',
                training_performed=False,inference_used=False)
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(stats,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
