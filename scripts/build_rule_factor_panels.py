"""Offline, evaluation-only panels separating wording, numeric facts and OOD structure.

Frozen training files are only read. Recipe answers and independently parsed
actual-text answers must agree before any panel is written.
"""
import argparse
import ast
import collections
import copy
from datetime import datetime
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import random
import re

from validate_rule_expansion import exact, fact_expression, text_math, text_reasoning, validate_row

NEW_WORDINGS=('请告诉我这个算式的计算值：{}。','把这道算式求值后告诉我：{}。',
              '这道计算题最后得到什么数：{}。','麻烦算出这个式子的结果：{}。')
LOGIC_HEADERS=('已知：','有这些大小关系：','只根据下面的事实判断：','请阅读这些比较事实：','下面给出几条信息：','考虑以下条件：')


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):h.update(block)
    return h.hexdigest()


def digest(text):return hashlib.sha256(text.encode()).hexdigest()
def skeleton(prompt):return re.sub(r'\d+(?:\.\d+)?','#',prompt)
def number(value):
    value=Fraction(value)
    return str(value.numerator) if value.denominator==1 else f'{value.numerator}/{value.denominator}'


def operation_shape(expr):
    source=expr.replace('×','*').replace('÷','/')
    def visit(node):
        if isinstance(node,ast.Constant):return 'n',0,1
        if isinstance(node,ast.BinOp):
            # Printed fraction literals are one numeric operand, not a step.
            if '÷' not in expr and isinstance(node.op,ast.Div) and isinstance(node.left,ast.Constant) and isinstance(node.right,ast.Constant):return 'n',0,1
            a,na,aa=visit(node.left);b,nb,ab=visit(node.right)
            op={ast.Add:'+',ast.Sub:'-',ast.Mult:'*',ast.Div:'/'}[type(node.op)]
            return f'({a}{op}{b})',na+nb+1,aa+ab
        raise ValueError('unsupported shape')
    return visit(ast.parse(source,mode='eval').body)


def math_info(prompt):
    d=text_math(prompt)
    if d['kind']=='arithmetic':
        shape,operations,operands=operation_shape(d['expression'])
    else:shape,operations,operands=d['kind'],1,2
    return dict(d,shape=shape,operations=operations,operands=operands)


def inspect_panel(row):
    if row.get('metadata',{}).get('evaluation_only') is not True or row['metadata'].get('training_allowed') is not False:
        raise ValueError('evaluation-only policy missing')
    messages=row['messages']
    if [m['role'] for m in messages]!=['user','assistant']:raise ValueError('roles')
    prompt,output=[m['content'] for m in messages]
    if any('\n' in t or '\r' in t for t in (prompt,output)) or prompt.startswith('【'):raise ValueError('non-natural or multiline')
    if len(prompt)+len(output)+100>2048:raise ValueError('conservative character/context bound')
    if row['capability']=='reasoning':
        d=text_reasoning(prompt)
        if output!=d['value'] or row['answer']!=output:raise ValueError('wrong actual logic answer')
        if d['structure']['facts'] not in (5,6) or d['structure']['query_seen']!=2:raise ValueError('logic challenge structure')
        hops=len(d['path'])-1 if d['path'] else None
        if hops is not None and hops<2:raise ValueError('known answer not multihop')
        return dict(d,facts=d['structure']['facts'],query_seen=d['structure']['query_seen'],hops=hops)
    original=prompt
    if row['axis']=='seen_fact_new_wording':
        prefix=re.match(r'题纸编号\d+，这个编号不参与计算。',prompt)
        prefix=prefix[0] if prefix else ''
        text=prompt[len(prefix):]
        m=re.fullmatch(r'(?:请告诉我这个算式的计算值：|把这道算式求值后告诉我：|这道计算题最后得到什么数：|麻烦算出这个式子的结果：)(.+)。(只给结果。|请列出每一步算式，最后写答案。)',text)
        if not m:raise ValueError('unparsed new wording')
        prompt=prefix+'请计算：'+m[1]+'。'+m[2]
    # The existing independent Fraction AST/trace oracle consumes an exact
    # expression extracted from the actual panel text, never the recipe.
    oracle={'id':'panel-oracle','capability':'math','subject':'mathematics','category':'panel',
            'scene_id':'panel','split':'opened-dev','answer':row['answer'],'metadata':{},
            'messages':[{'role':'user','content':prompt},{'role':'assistant','content':output}]}
    validate_row(oracle)
    d=math_info(prompt)
    if row['axis']=='OOD_structure_challenge' and (d['operations']!=3 or d['operands']!=4 or '(' not in original):
        raise ValueError('expected 4 operands / 3 operations with parentheses')
    return d


def panel_row(prompt,output,cap,axis,pool,index,category,scene,reference=None,metadata=None):
    return {'id':f'rule-factor-v1:{axis}:{pool}:{index:05d}','capability':cap,
            'subject':'mathematics' if cap=='math' else 'reasoning','category':category,
            'scene_id':scene,'split':'opened-dev','axis':axis,'pool':pool,
            'answer':output.split('答案：')[-1],
            'messages':[{'role':'user','content':prompt},{'role':'assistant','content':output}],
            'reference':reference or {},'metadata':{'evaluation_only':True,'training_allowed':False,**(metadata or {})}}


def math_challenge(rng,index):
    a,b,c,d=[rng.randint(10,99) for _ in range(4)]
    kind=index%4
    if kind==0:
        c,d=sorted((c,d),reverse=True);expr=f'({a}+{b})×({c}-{d})';value=(a+b)*(c-d)
    elif kind==1:
        expr=f'({a}×{b}+{c})÷{d}';value=Fraction(a*b+c,d)
    elif kind==2:
        c,d=sorted((c,d),reverse=True);expr=f'{a}+({b}×({c}-{d}))';value=a+b*(c-d)
    else:
        a,b=sorted((a,b),reverse=True);expr=f'({a}-{b})×({c}+{d})';value=(a-b)*(c+d)
    prompt=f'题纸编号{rng.randint(2,9999)}，这个编号不参与计算。请计算：{expr}。只给结果。'
    return panel_row(prompt,number(value),'math','OOD_structure_challenge','familiar_numeric_widths',index,
                     f'four_operand_three_operation_{kind}','math-factor:'+digest(fact_expression(expr)),
                     metadata={'recipe':kind,'format':'direct','structural_operations':3,'numeric_operand_widths':[len(str(x)) for x in (a,b,c,d)]})


def logic_group(rng,pool,pool_label,index):
    facts=5+index%2;kind=(index//2)%4
    if kind==0:
        edges=[(0,1),(1,2),(3,2),(3,4),(5,4)]+([(5,6)] if facts==6 else [])
    elif kind==1:
        edges=[(0,1),(1,2),(0,3),(3,4),(0,5)]+([(5,6)] if facts==6 else [])
    elif kind==2:
        edges=[(0,1),(1,2),(2,3),(4,5),(5,6)]+([(6,7)] if facts==6 else [])
    else:
        edges=[(0,1),(0,2),(1,3),(2,3),(3,4)]+([(4,5)] if facts==6 else [])
    size=1+max(max(e) for e in edges);names=rng.sample(pool,size)
    # Builder computes finite transitive closure by repeated set expansion;
    # inspect_panel independently parses text and uses the frozen BFS oracle.
    closure=set(edges)
    while True:
        extra={(a,d) for a,b in closure for c,d in closure if b==c}-closure
        if not extra:break
        closure.update(extra)
    known=[(a,b) for a,b in closure if (a,b) not in edges]
    unknown=[(a,b) for a in range(size) for b in range(size) if a!=b and (a,b) not in closure and (b,a) not in closure]
    a,b=rng.choice(known);u,v=rng.choice(unknown)
    rng.shuffle(edges);inverse=set(rng.sample(range(facts),rng.randrange(facts+1)))
    clauses=[f'{names[y]}比{names[x]}小' if i in inverse else f'{names[x]}比{names[y]}大' for i,(x,y) in enumerate(edges)]
    scene='logic-factor:'+digest(json.dumps(sorted((names[x],names[y]) for x,y in edges),ensure_ascii=False))
    header=rng.choice(LOGIC_HEADERS);qword=rng.choice(('问题：','请问：','判断：'))
    result=[]
    for j,(x,y,label) in enumerate(((a,b,'是'),(b,a,'否'),(u,v,'无法确定'))):
        prompt=header+'；'.join(clauses)+'。'+qword+f'{names[x]}比{names[y]}大吗？只回答是、否或无法确定。'
        result.append(panel_row(prompt,label,'reasoning','OOD_structure_challenge',pool_label,index*3+j,
                                f'facts{facts}-topology{kind}',scene,
                                metadata={'fact_count':facts,'query_in_evidence':True,'known_min_hops':2,'format':'direct'}))
    return result


def select_round_robin(buckets,target):
    selected=[];positions=collections.Counter()
    while len(selected)<target:
        changed=False
        for key in sorted(buckets):
            p=positions[key]
            if p<len(buckets[key]):selected.append(buckets[key][p]);positions[key]+=1;changed=True
            if len(selected)>=target:break
        if not changed:break
    return selected


def build(source_root,out,target=1000,logic_rows=1002,seed=20261203):
    if out.exists():raise FileExistsError(out)
    rng=random.Random(seed);source_manifest=json.loads((source_root/'manifest.json').read_text(encoding='utf8'))
    required=('math.train.jsonl','math.opened-dev.jsonl','reasoning.train.jsonl','reasoning.sealed.jsonl')
    binding={}
    for name in required:
        actual=sha(source_root/name)
        if actual!=source_manifest['files'][name]['sha256']:raise ValueError('source freeze mismatch '+name)
        binding[name]={'sha256':actual,'path':str((source_root/name).resolve())}
    train_facts=set();train_skeletons=set();train_shapes=set();shells=set();wording_sources=collections.defaultdict(list)
    max_train_operations=0
    train_path=source_root/'math.train.jsonl'
    for n,line in enumerate(train_path.open(encoding='utf8'),1):
        row=json.loads(line);prompt=row['messages'][0]['content'];d=math_info(prompt)
        train_facts.add(d['fact']);train_skeletons.add(skeleton(prompt));train_shapes.add(d['shape'])
        max_train_operations=max(max_train_operations,d['operations'])
        if d['kind']=='arithmetic' and d['expression'] in prompt:
            shells.add(skeleton(prompt.replace(d['expression'],'<expression>')))
            if len(wording_sources[row['category']])<target:wording_sources[row['category']].append((row,d))
        if n%100000==0:print(f'parsed_actual_math_train={n}',flush=True)
    seen_panel=[]
    for i,(original,d) in enumerate(select_round_robin(wording_sources,target)):
        p=original['messages'][0]['content'];prefix=re.match(r'题纸编号\d+，这个编号不参与计算。',p)
        prefix=prefix[0] if prefix else ''
        suffix='请列出每一步算式，最后写答案。' if '列出每一步' in p else '只给结果。'
        prompt=prefix+NEW_WORDINGS[i%len(NEW_WORDINGS)].format(d['expression'])+suffix
        if skeleton(prompt) in train_skeletons:raise ValueError('wording not actually new')
        item=panel_row(prompt,original['messages'][-1]['content'],'math','seen_fact_new_wording','actual_train_fact',i,
                       original['category'],original['scene_id'],
                       {'source_id':original['id'],'source_scene_id':original['scene_id'],**binding['math.train.jsonl']},
                       {'format':'trace' if '列出每一步' in p else 'direct','fact_sha256':digest(d['fact']),'new_arithmetic_generalization':False})
        check=inspect_panel(item)
        if check['fact']!=d['fact'] or check['fact'] not in train_facts:raise ValueError('seen fact changed')
        seen_panel.append(item)
    eligible=collections.defaultdict(list);dev_counts=collections.Counter()
    for line in (source_root/'math.opened-dev.jsonl').open(encoding='utf8'):
        original=json.loads(line);p=original['messages'][0]['content'];d=math_info(p)
        dev_counts['rows']+=1
        familiar=skeleton(p) in train_skeletons and d['shape'] in train_shapes
        if familiar:dev_counts['familiar_actual_skeleton_and_shape']+=1
        if familiar and d['fact'] not in train_facts:eligible[original['category']].append((original,d))
    new_fact_panel=[]
    for i,(original,d) in enumerate(select_round_robin(eligible,target)):
        item=panel_row(original['messages'][0]['content'],original['messages'][-1]['content'],'math','new_fact_familiar_wording',
                       'frozen_opened_dev_new_fact',i,original['category'],original['scene_id'],
                       {'source_id':original['id'],'source_scene_id':original['scene_id'],**binding['math.opened-dev.jsonl']},
                       {'format':original['metadata']['format'],'fact_sha256':digest(d['fact']),'actual_train_skeleton_match':True,'actual_train_operation_shape_match':True})
        inspect_panel(item);new_fact_panel.append(item)
    math_ood=[];ood_facts=set();i=0
    while len(math_ood)<target:
        item=math_challenge(rng,i);i+=1;d=inspect_panel(item)
        if d['fact'] in ood_facts:continue
        if d['shape'] in train_shapes or d['operations']<=max_train_operations:raise ValueError('OOD structure is not novel')
        shell=skeleton(item['messages'][0]['content'].replace(d['expression'],'<expression>'))
        if shell not in shells:raise ValueError('OOD instruction not familiar')
        ood_facts.add(d['fact']);item['reference']={'familiar_instruction_source':binding['math.train.jsonl'],'training_max_operations':max_train_operations}
        math_ood.append(item)
    pools={}
    for pool_label,name in (('familiar_train_names','reasoning.train.jsonl'),('novel_sealed_names','reasoning.sealed.jsonl')):
        names=set()
        for line in (source_root/name).open(encoding='utf8'):
            prompt=json.loads(line)['messages'][0]['content'];names.update(re.findall(r'[林苏周][\u4e00-\u9fff]{2}',prompt))
        pools[pool_label]=sorted(names)
    if set(pools['familiar_train_names'])&set(pools['novel_sealed_names']):raise ValueError('entity pools overlap')
    panels={'math.seen-fact-new-wording.jsonl':seen_panel,'math.new-fact-familiar-wording.jsonl':new_fact_panel,
            'math.ood-four-operand.jsonl':math_ood}
    for pool_label in pools:
        values=[];seen_scenes=set();index=0
        for group_index in range(logic_rows//3):
            while True:
                group=logic_group(rng,pools[pool_label],pool_label,index);index+=1
                if group[0]['scene_id'] not in seen_scenes:break
            seen_scenes.add(group[0]['scene_id'])
            for item in group:
                d=inspect_panel(item)
                if not set(d['entities'])<=set(pools[pool_label]):raise ValueError('entity escaped pool')
                source_name='reasoning.train.jsonl' if pool_label=='familiar_train_names' else 'reasoning.sealed.jsonl'
                item['reference']={'entity_pool_source':binding[source_name],'entity_pool_size':len(pools[pool_label]),'training_max_facts':4}
            values.extend(group)
        panels[f'reasoning.ood-five-six.{pool_label}.jsonl']=values
    out.mkdir(parents=True)
    manifest={'schema':'rule-factor-panels-v1','created_at':datetime.now().astimezone().isoformat(),'seed':seed,
              'evaluation_only':True,'training_allowed':False,'training_performed':False,'deployment':False,
              'source_manifest_sha256':sha(source_root/'manifest.json'),'source_files':binding,
              'source_scan':{'actual_math_train_rows':n,'actual_train_unique_facts':len(train_facts),'actual_train_skeletons':len(train_skeletons),
                             'actual_train_max_operations':max_train_operations,'dev_filter':dict(dev_counts),
                             'eligible_dev_by_family':{k:len(v) for k,v in eligible.items()},'entity_pool_sizes':{k:len(v) for k,v in pools.items()}},
              'axis_policy':{'seen_fact_new_wording':'Actual training fact and exact original answer/trace requirement; changed instruction only, not unseen arithmetic evidence.',
                             'new_fact_familiar_wording':'Frozen opened-dev examples with unseen normalized numeric facts AND actual train-matching question skeleton/operation shape; actual messages unchanged.',
                             'OOD_structure_challenge':'Math 4 operands/3 operations (train<=2); logic 5/6 facts (train<=4). Explicit OOD challenge, not an in-distribution basic-task gate; do not require TV<.05.'},
              'limitations':['Seen-wording panel covers symbolic arithmetic families, not every word-problem/compare/remainder family.',
                             'New-fact familiar-wording panel is restricted to eligible original dev families, not every math operation.',
                             'OOD structure examples also use new numeric facts or graphs; these are structure challenges, not a randomized causal proof isolating only structure.',
                             'Only finite fixed grammar/structures; no model generation, CE/stop/whole-group model accuracy measured.',
                             'All panels have been opened for data validation; sealed names refer to original pool provenance, not a never-opened panel.',
                             'Character-bound context gate includes a100-char reserve, not target-tokenizer/persona encoding; actual encoding remains required before evaluation.'],
              'files':{},'scripts_sha256':{p.name:sha(p) for p in [Path(__file__),Path(__file__).with_name('test_rule_factor_panels.py'),Path(__file__).with_name('validate_rule_expansion.py')]}}
    for filename,items in panels.items():
        contents=set();facts=set();labels=collections.Counter();categories=collections.Counter();modes=collections.Counter();scenes=collections.defaultdict(collections.Counter);maximum=0
        for item in items:
            d=inspect_panel(item);raw=json.dumps(item['messages'],ensure_ascii=False,separators=(',',':'))
            if raw in contents:raise ValueError('duplicate messages within panel')
            contents.add(raw);categories[item['category']]+=1;labels[item['answer']]+=1;modes[item['metadata'].get('format','direct')]+=1
            maximum=max(maximum,sum(len(m['content']) for m in item['messages']))
            if item['capability']=='reasoning':scenes[item['scene_id']][item['answer']]+=1
            else:
                if d['fact'] in facts:raise ValueError('duplicate math fact within panel')
                facts.add(d['fact'])
        if scenes and any(c!=collections.Counter({'是':1,'否':1,'无法确定':1}) for c in scenes.values()):raise ValueError('incomplete logic groups')
        path=out/filename
        with path.open('x',encoding='utf8',newline='\n') as handle:
            for item in items:handle.write(json.dumps(item,ensure_ascii=False,separators=(',',':'))+'\n')
        manifest['files'][filename]={'rows':len(items),'requested_rows':logic_rows if filename.startswith('reasoning') else target,'shortfall':max(0,(logic_rows if filename.startswith('reasoning') else target)-len(items)),
                                    'sha256':sha(path),'unique_contents':len(contents),'unique_facts_or_scenes':len(scenes) if scenes else len(facts),
                                    'categories':dict(categories),'modes':dict(modes),'labels':dict(labels) if scenes else None,'max_content_characters':maximum}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'evaluation_only':True,'panels':{k:v['rows'] for k,v in manifest['files'].items()},'source_train_max_operations':max_train_operations},ensure_ascii=False),flush=True)
    return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source-root',type=Path,default=Path('data/rule-expansion-v1/inventory-v2'));p.add_argument('--out',type=Path,required=True)
    p.add_argument('--target',type=int,default=1000);p.add_argument('--logic-rows',type=int,default=1002);p.add_argument('--seed',type=int,default=20261203)
    a=p.parse_args();build(a.source_root,a.out,a.target,a.logic_rows,a.seed)
