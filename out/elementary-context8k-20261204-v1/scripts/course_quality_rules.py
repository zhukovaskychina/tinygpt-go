"""Offline, conservative corpus checks. Never imported by model serving.

Closed-grammar facts can be recomputed. Open-language matches are suspicions,
not semantic judgements. Every modification is returned with evidence.
"""
import collections
import copy
import json
import math
import re
from fractions import Fraction
from course_row_contract import adapt_wire, canonical, checked_messages, digest, restore_wire, validate_wire
from validate_rule_expansion import exact, text_math, text_reasoning

LAUGH = re.compile(r'^(?:哈{2,}|嘿{2,})(?:[，,！!。.]|\s)+')
SYMBOL = '甲乙丙丁戊己庚辛壬癸'


def bind_answer(row, value):
    text = row['messages'][-1]['content']
    start = text.rfind('答案：')
    start = start + 3 if start >= 0 else 0
    end = len(text.rstrip('。.!！?？ \t'))
    if text[start:end] != value:
        raise ValueError('answer binding disagrees with output')
    row['answer'] = value
    row['answer_spans'] = [{'message_index': len(row['messages'])-1, 'start': start, 'end': end}]


def _schema_check(value, schema):
    """Validate supported JSON Schema constructs; unsupported ones fail closed."""
    allowed = {'type','properties','required','additionalProperties','items','enum','description','title','default','minimum','maximum','minLength','maxLength','minItems','maxItems'}
    if set(schema)-allowed:
        raise ValueError('unsupported schema constraints: '+str(sorted(set(schema)-allowed)))
    kind = schema.get('type')
    types = {'string':lambda x:isinstance(x,str), 'integer':lambda x:type(x)is int,
             'number':lambda x:type(x)in(int,float), 'boolean':lambda x:type(x)is bool,
             'object':lambda x:isinstance(x,dict), 'array':lambda x:isinstance(x,list), 'null':lambda x:x is None}
    if kind not in types or not types[kind](value):
        raise ValueError('schema type mismatch/unsupported type: '+str(kind))
    if 'enum' in schema and value not in schema['enum']:raise ValueError('schema enum')
    if kind == 'object':
        props = schema.get('properties',{})
        if any(key not in value for key in schema.get('required',[])):raise ValueError('missing required argument')
        if schema.get('additionalProperties') is False and set(value)-set(props):raise ValueError('unknown argument')
        for key,item in value.items():
            if key in props:_schema_check(item,props[key])
            elif isinstance(schema.get('additionalProperties'),dict):_schema_check(item,schema['additionalProperties'])
    if kind == 'array' and 'items' in schema:
        for item in value:_schema_check(item,schema['items'])
    for constraint,failed in [('minimum',lambda x:value<x),('maximum',lambda x:value>x),
                             ('minLength',lambda x:len(value)<x),('maxLength',lambda x:len(value)>x),
                             ('minItems',lambda x:len(value)<x),('maxItems',lambda x:len(value)>x)]:
        if constraint in schema and failed(schema[constraint]):raise ValueError('schema '+constraint)


def _legacy_graph(prompt):
    match = re.fullmatch(r'请根据已知信息回答。(.+)(['+SYMBOL+r'])和(['+SYMBOL+r'])谁大？请写出推导过程。',prompt)
    if not match:raise ValueError('outside symbolic grammar')
    facts,a,b = match.groups();edges=[];clauses={}
    for clause in facts.rstrip('。').split('。'):
        m=re.fullmatch('(['+SYMBOL+'])比(['+SYMBOL+'])(大|小)',clause)
        if not m:raise ValueError('outside symbolic fact grammar')
        x,y,d=m.groups();edge=(x,y) if d=='大' else (y,x);edges.append(edge);clauses[edge]=clause
    graph=collections.defaultdict(list)
    for x,y in edges:graph[x].append(y)
    def path(x,y):
        queue=collections.deque([(x,[x])]);seen={x}
        while queue:
            x,p=queue.popleft()
            for z in graph[x]:
                if z==y:return p+[z]
                if z not in seen:seen.add(z);queue.append((z,p+[z]))
    if a==b or any(path(x,x) for edge in edges for x in edge):raise ValueError('cyclic relation')
    p=path(a,b) or path(b,a)
    value=p[0]+'比'+p[-1]+'大' if p else '无法确定'
    return value,p,clauses,edges


def analyze(source, patches=None):
    row=copy.deepcopy(source);findings=[];coverage={};quarantine=False
    def note(rule,confidence,evidence,action):
        nonlocal quarantine
        findings.append({'rule':rule,'confidence':confidence,'evidence':evidence,'action':action})
        if action=='quarantine':quarantine=True
    def replace(index,value,rule,confidence='confirmed'):
        old=row['messages'][index]['content']
        if old!=value:
            row['messages'][index]['content']=value
            note(rule,confidence,{'message_index':index,'before':old,'after':value},'repair')

    # Human-inspected narrow edits are guarded by both identity and frozen text.
    patches=patches or {};patch=patches.get('rows',{}).get(row['id'])
    if patch:
        if digest(source['messages'])!=patch['messages_sha256']:raise ValueError('exact patch source drift: '+row['id'])
        for edit in patch['replacements']:
            index=edit['message_index'];old=row['messages'][index]['content']
            if edit['before'] not in old:raise ValueError('exact patch missing literal')
            replace(index,old.replace(edit['before'],edit['after']), 'inspected_exact_patch')
    parent_patch=patches.get('parents',{}).get(row['source_document_id'])
    if parent_patch:
        if row['id'] not in parent_patch['row_ids']:raise ValueError('unexpected sibling for parent patch')
        for edit in parent_patch['replacements']:
            for i,m in enumerate(row['messages']):
                if edit['before'] in m['content']:replace(i,m['content'].replace(edit['before'],edit['after']),'inspected_parent_literal_patch')
            evidence=row.get('metadata',{}).get('evidence')
            if isinstance(evidence,list):row['metadata']['evidence']=[x.replace(edit['before'],edit['after']) if isinstance(x,str) else x for x in evidence]
        if row.get('metadata',{}).get('source_body_sha256'):
            row['metadata']['source_body_sha256_scope']='frozen original source body before literal repair'
            row['metadata']['repaired_messages_sha256']=digest(row['messages'])
    cap=row['capability']
    if cap=='tools':
        try:
            wire=row['wire_messages'];validate_wire(wire)
            # Original carrier map must already restore the authoritative wire.
            if restore_wire(source['messages'],source['metadata']['adapter_map'])!=source['wire_messages']:
                raise ValueError('source carrier/wire disagreement')
            context=json.loads(wire[0]['content']);tools=context['tools'];by_name={};converted=0
            for tool in tools:
                if 'inputSchema' not in tool:
                    parameters=tool.get('parameters')
                    if not isinstance(parameters,dict) or not all(isinstance(v,str) and v in ('string','integer','number','boolean','object','array') for v in parameters.values()):
                        raise ValueError('unsupported legacy parameters shape')
                    tool['inputSchema']={'type':'object','properties':{k:{'type':v} for k,v in parameters.items()},'required':list(parameters),'additionalProperties':False}
                    del tool['parameters'];converted+=1
                if tool['name'] in by_name:raise ValueError('duplicate tool name')
                by_name[tool['name']]=tool['inputSchema']
            for message in wire[2:]:
                if message['role']=='assistant' and message['content'].lstrip().startswith('{'):
                    call=json.loads(message['content'])
                    if set(call)=={'name','call_id','arguments'}:
                        if call['name'] not in by_name:raise ValueError('call to unregistered tool')
                        _schema_check(call['arguments'],by_name[call['name']])
            if converted:
                wire[0]['content']=canonical(context);row['messages'],mapping=adapt_wire(wire)
                row['metadata']['adapter_map']=mapping
                note('tool_schema_flat_to_inputSchema','standardization',{'tools_converted':converted},'repair')
            coverage['tool_identity_and_argument_schema']='checked; result content not independently executed'
        except (ValueError,KeyError,TypeError) as e:
            unsupported='unsupported' in str(e)
            note('tool_contract_unsupported' if unsupported else 'tool_contract_invalid','suspected' if unsupported else 'confirmed',str(e),'quarantine')
    if cap=='reading' and row.get('category')=='gpu2-knowledge':
        kind=row.get('metadata',{}).get('reading_kind')
        if kind:
            row['category']='reading-'+kind
            note('reading_category','confirmed',{'before':'gpu2-knowledge','after':row['category']},'repair')
        else:note('reading_category_unknown','suspected','missing reading_kind','quarantine')
    if cap=='math':
        try:parsed=text_math(row['messages'][0]['content'])
        except (ValueError,SyntaxError,ZeroDivisionError):coverage['math']='outside supported grammar'
        else:
            coverage['math']='closed grammar answer checked'
            output=row['messages'][-1]['content'];value=str(parsed['value']);trace='请列出每一步算式，最后写答案。' in row['messages'][0]['content']
            if parsed['kind']=='arithmetic':
                answer=output.split('答案：')[-1].rstrip('。')
                try:valid=exact(answer)==parsed['value']
                except (ValueError,SyntaxError,ZeroDivisionError):valid=False
                expr=parsed['expression'];fraction=re.fullmatch(r'(\d+)/(\d+)([+-])(\d+)/(\d+)',expr)
                if trace and fraction:
                    a,b,op,c,d=fraction.groups();a,b,c,d=map(int,(a,b,c,d));denom=math.lcm(b,d);left=a*(denom//b);right=c*(denom//d)
                    steps=[]
                    if b!=denom:steps.append(f'{a}/{b}={left}/{denom}')
                    if d!=denom:steps.append(f'{c}/{d}={right}/{denom}')
                    steps.append(f'({left}{op}{right})/{denom}={value}')
                    for step in steps:
                        x,y=step.split('=')
                        if exact(x)!=exact(y):raise AssertionError('repair produced false fraction step')
                    replace(len(row['messages'])-1,'；'.join(steps+['答案：'+value]),'fraction_explicit_steps','standardization' if valid else 'confirmed')
                elif not valid:
                    replace(len(row['messages'])-1,(expr+'='+value+'；答案：'+value) if trace else value,'math_gold_recomputed')
                elif trace:
                    for step in output.split('；')[:-1]:
                        try:
                            x,y=step.split('=');truth=exact(x)==exact(y)
                        except (ValueError,SyntaxError,ZeroDivisionError):truth=False
                        if not truth:note('math_trace_invalid','confirmed',step,'quarantine')
                    nested=re.fullmatch(r'\((.+)\)([+×-])(.+)',expr)
                    expected=[nested[1],str(exact(nested[1]))+nested[2]+nested[3]] if nested else [expr]
                    actual_steps=output.split('；')[:-1]
                    if len(actual_steps)!=len(expected) or any(step.split('=')[0]!=left for step,left in zip(actual_steps,expected)):
                        note('math_trace_structure','suspected',{'expected_lefts':expected,'actual_steps':actual_steps},'quarantine')
            elif output!=value:replace(len(row['messages'])-1,value,'math_gold_recomputed')
            # Answer metadata and loss offsets must agree even when text stays.
            actual_answer=row['messages'][-1]['content'].split('答案：')[-1].rstrip('。')
            # Equivalent decimal and fraction spellings are both valid gold.
            bind_answer(row,actual_answer)
    if cap=='reasoning':
        try:parsed=text_reasoning(row['messages'][0]['content'])
        except ValueError:coverage['reasoning']='outside supported grammar'
        else:
            coverage['reasoning']='closed grammar closure and proof checked'
            value=parsed['value'];proof='一条依据' in row['messages'][0]['content'];output=row['messages'][-1]['content']
            expected=('证据不足；答案：无法确定' if value=='无法确定' else '依据：'+'>'.join(parsed['path'])+'；答案：'+value) if proof else value
            valid=output==value if not proof else output=='证据不足；答案：无法确定' if value=='无法确定' else False
            if proof and value!='无法确定':
                m=re.fullmatch(r'依据：(.+)；答案：'+value,output)
                if m:
                    chain=m[1].split('>');ends=parsed['query'] if value=='是' else parsed['query'][::-1]
                    valid=chain[0]==ends[0] and chain[-1]==ends[1] and all((a,b) in parsed['edges'] for a,b in zip(chain,chain[1:]))
            if not valid:replace(len(row['messages'])-1,expected,'reasoning_answer_or_edge_recomputed')
            bind_answer(row,value)
    if cap=='cot':
        try:value,path,clauses,edges=_legacy_graph(row['messages'][0]['content'])
        except ValueError:coverage['cot']='outside supported symbolic grammar'
        else:
            coverage['cot']='symbolic final checked; prose proof only narrowly checked'
            output=row['messages'][-1]['content'];final=output.split('答案：')[-1].rstrip('。')
            relation=re.fullmatch('(['+SYMBOL+'])比(['+SYMBOL+'])(大|小)',final)
            equivalent=final==value
            if relation and path:
                x,y,d=relation.groups();equivalent=((x,y) if d=='大' else (y,x))==(path[0],path[-1])
            fake=path and len(path)==2 and ('连起来' in output or '传递' in output or '多步' in output)
            if fake or not equivalent:
                gold=final if equivalent else value
                if path:
                    evidence='，'.join(clauses[(a,b)] for a,b in zip(path,path[1:]));text='推导：已知'+evidence+'，因此'+value+'。答案：'+gold+'。'
                else:text='推导：已知条件没有给出两者的大小关系。答案：无法确定。'
                replace(len(row['messages'])-1,text,'cot_single_hop_false_chain' if fake else 'cot_final_recomputed','instructional' if fake and equivalent else 'confirmed')
            bind_answer(row,row['messages'][-1]['content'].split('答案：')[-1].rstrip('。'))
    if cap=='dialogue':
        laughs=[i for i,m in enumerate(row['messages']) if m['role']=='assistant' and LAUGH.match(m['content'])]
        if len(laughs)>=3:
            for i in laughs[1:]:
                after=LAUGH.sub('',row['messages'][i]['content'])
                if after.strip():replace(i,after,'repeated_laughter_prefix','style')
        for i in range(0,len(row['messages'])-1,2):
            user=row['messages'][i]['content'];reply=row['messages'][i+1]['content']
            if re.search('哈气|躲开|不理(?:我|人)|生气',user) and re.search('(?:它|这个名字).{0,20}(?:很开心|更开心|喜欢|萌点)',reply) and not re.search('不一定|未必|不能|不代表|不等于|可能不是|未见得',reply):
                note('pet_affect_unsupported','suspected',{'message_index':i+1,'user':user,'assistant':reply},'quarantine')
        closing=[i for i in range(0,len(row['messages']),2) if re.search('就这么定|就这么说定|就这样定|先这样|行啦|就按这个',row['messages'][i]['content'])]
        if len(closing)>=3:note('repeated_closure_loop','suspected',{'user_message_indices':closing},'quarantine')
    if cap=='essay':
        text=row['messages'][-1]['content']
        # Same-object temporal mismatch is only a candidate; stories can explain it.
        for m in re.finditer(r'(?:要|准备|正要|打算).{0,12}去.{0,8}拿(筷子|碗|书包|雨伞|钥匙)',text):
            later=re.search('手里(?:的|拿着的?)'+re.escape(m[1]),text[m.end():m.end()+100])
            if later and not re.search('拿起|拿到|取来|取出|已经|才发现|原来',text[m.end():m.end()+later.end()]):
                note('essay_object_continuity','suspected',text[max(0,m.start()-20):m.end()+100],'quarantine');break
        if re.search(r'《[^》]*的准备时[^》]*》',row['messages'][0]['content']):note('essay_stitched_title','suspected',row['messages'][0]['content'],'quarantine')
    try:checked_messages(row['messages'])
    except ValueError as e:note('message_contract_invalid','confirmed',str(e),'quarantine')
    changed=row!=source
    if changed:
        row['metadata']['mechanical_repair']={'version':'course-quality-rules-v1','original_id':source['id'],'original_record_sha256':digest(source),'rules':list(dict.fromkeys(f['rule'] for f in findings if f['action']=='repair')),'semantic_review':'not established'}
        row['id']=cap+':'+digest(row['messages'])
        if source.get('fact_id','').startswith('visible-inputs:'):
            row['metadata']['original_fact_id']=source['fact_id'];row['fact_id']='visible-inputs:'+digest([m['content'] for m in row['messages'] if m['role']=='user'])
        row['split']='unassigned';row['training_ready']=False;row['deployment']=False
    return {'row':row,'findings':findings,'quarantine':quarantine,'coverage':coverage,'changed':changed}
