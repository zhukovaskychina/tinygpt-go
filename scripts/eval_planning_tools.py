#!/usr/bin/env python3
"""Closed-loop OFFLINE tool evaluation. Model-selected calls get real results.

Reference assistant/tool messages are scoring data only. They never enter a
model prompt. Pure-model math scores must be reported separately from this
explicitly authorized simulated calculator/tool benchmark.
"""
import argparse
from collections import Counter
import copy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

from build_planning_tools import adapt_wire,restore_wire,SPECS
from prompt_contract import TASK_LABELS,assert_no_task_markers

SCORING_CONTRACT='tools-closedloop-v2-actual-result-binding'


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def read_jsonl(path):
    with Path(path).open(encoding='utf-8') as f:return [json.loads(s) for s in f if s.strip()]


def strict_json(text):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('duplicate JSON key')
            result[key]=value
        return result
    return json.loads(text,object_pairs_hook=pairs,parse_constant=lambda value:(_ for _ in ()).throw(ValueError('nonfinite JSON')))


def bind_schema(schema):
    """Bind declared tool semantics, never a user question/family/trace."""
    desc=schema['description'];params=schema['parameters']
    weather_patterns=(r'查询本场景固定离线天气夹具，参数(city|location|city_name)是城市名称；不是实时天气；可能返回城市错误或服务失败。',
                      r'读取本场景的固定离线天气记录，(city|location|city_name)表示城市；不提供实时天气，失败时返回错误。')
    for pattern in weather_patterns:
        if match:=re.fullmatch(pattern,desc):
            key=match[1]
            if params!={key:'string'}:raise ValueError('declared weather parameter differs from schema semantics')
            return dict(operation='captured_weather',parameters=params,operands=None,city_parameter=key)
    if desc in ('读取本场景固定离线时钟记录，返回记录的时间文本；不访问实时系统时钟。',
                '从本场景离线时钟夹具返回时间文本，不读取真实当前时间。'):
        if params!={}:raise ValueError('registered captured clock has no parameters')
        return dict(operation='captured_time',parameters={},operands=None)
    for operation,(_,descriptions,expected) in SPECS.items():
        if desc in descriptions:
            if params!=expected:raise ValueError('declared schema description/parameters disagree')
            return dict(operation=operation,parameters=params,operands=('left','right') if operation in ('multiply','subtract') else None)
    match=re.fullmatch(r'(?:计算|返回)([a-z_]+)(乘|减|加)([a-z_]+)(?:，返回整数结果。|的整数结果。)',desc)
    if match:
        left,verb,right=match.groups()
        if left==right or params!={left:'integer',right:'integer'}:raise ValueError('arithmetic schema parameter mismatch')
        return dict(operation={'乘':'multiply','减':'subtract','加':'add'}[verb],parameters=params,operands=(left,right))
    legacy={
      '计算两个整数a加b，返回整数结果。':('add',{'a':'integer','b':'integer'},('a','b')),
      '计算两个整数a乘b，返回整数结果。':('multiply',{'a':'integer','b':'integer'},('a','b')),
      '查询本场景固定离线天气夹具；不是实时天气；可能返回城市错误。':('captured_weather',{'city':'string'},None),
      '查询本场景固定离线时钟夹具，返回时间文本；不是实时系统时钟。':('captured_time',{},None)}
    if desc in legacy:
        operation,expected,operands=legacy[desc]
        if params!=expected:raise ValueError('captured schema mismatch')
        return dict(operation=operation,parameters=params,operands=operands)
    raise ValueError('unsupported declared schema semantics; no name guessing')


class OfflineExecutor:
    def __init__(self,schemas,world=None,fixtures=None):
        self.schemas={};self.world=copy.deepcopy(world or {});self.fixtures=copy.deepcopy(fixtures if fixtures is not None else self.world.get('execution_fixtures',{}));self.reservations=0
        for schema in schemas:
            name=schema['name']
            if not isinstance(name,str) or not name or name in self.schemas:raise ValueError('duplicate/invalid declared tool name')
            self.schemas[name]=bind_schema(schema)
    def validate(self,call):
        if not isinstance(call,dict) or set(call)!={'call_id','name','arguments'}:return 'invalid_call_envelope'
        if not isinstance(call['call_id'],str) or not call['call_id']:return 'invalid_call_id'
        if not isinstance(call['name'],str) or call['name'] not in self.schemas:return 'unknown_tool'
        args=call['arguments'];params=self.schemas[call['name']]['parameters']
        if not isinstance(args,dict) or set(args)!=set(params):return 'invalid_arguments'
        if any(type(args[k])!=(int if kind=='integer' else str) for k,kind in params.items()):return 'invalid_arguments'
        if any(isinstance(value,int) and abs(value)>10**12 for value in args.values()):return 'argument_safety_bound'
        return None
    def execute(self,call):
        error=self.validate(call)
        if error:raise ValueError(error)
        binding=self.schemas[call['name']];kind=binding['operation'];args=call['arguments'];world=self.world
        if kind in world.get('faults',{}):return dict(ok=False,error=world['faults'][kind])
        if kind in ('add','multiply','subtract'):
            left,right=binding['operands'];a,b=args[left],args[right]
            value=a+b if kind=='add' else a*b if kind=='multiply' else a-b
            if kind=='multiply' and value>world.get('calculator_limit',float('inf')):return dict(ok=False,error='range_exceeded')
            return dict(ok=True,value=value)
        if kind=='captured_weather':return copy.deepcopy(self.fixtures.get('weather',{}).get(args[binding.get('city_parameter','city')],dict(ok=False,error='fixture_unavailable')))
        if kind=='captured_time':return dict(ok=True,time=self.fixtures['time']) if 'time' in self.fixtures else dict(ok=False,error='fixture_unavailable')
        if kind=='search':
            books=[b for b in world.get('books',[]) if (b['topic'],b['grade'])==(args['topic'],args['grade'])]
            return dict(ok=True,book_id=books[0]['book_id'],title=books[0]['title']) if len(books)==1 else dict(ok=False,error='not_found')
        if kind in ('stock','price','reserve'):
            book=next((b for b in world.get('books',[]) if b['book_id']==args['book_id']),None)
            if book is None:return dict(ok=False,error='not_found')
            if kind=='stock':return dict(ok=True,available=book['available'])
            if kind=='price':return dict(ok=True,unit_price=book['unit_price'])
            if args['quantity']<1 or args['quantity']>book['available']:
                result=dict(ok=False,error='insufficient_stock')
                if 'boundary_split_index' in world:result['available']=book['available']
                return result
            book['available']-=args['quantity'];self.reservations+=1
            rid='UNUSED' if 'boundary_split_index' in world else 'R'+world['world_id'].rsplit('-',1)[-1]
            if self.reservations>1:rid+='-'+str(self.reservations)
            return dict(ok=True,reservation_id=rid,**({} if 'boundary_split_index' in world else {'quantity':args['quantity']}))
        if kind=='schedule':
            record=world.get('schedule',{}).get(args['day'])
            return dict(ok=True,**record) if record else dict(ok=False,error='no_schedule' if 'boundary_split_index' in world else 'not_found')
        if kind=='weather':
            record=world.get('weather',{}).get(args['city'])
            if 'boundary_split_index' in world:return dict(ok=False,error='service_unavailable')
            if record is None:return dict(ok=False,error='not_found')
            return dict(ok=True,weather=record['weather']) if record['available'] else dict(ok=False,error='service_unavailable')
        raise ValueError('unsupported bound operation')


def user_events_from_wire(wire):
    """Compile external user messages with structural clocks, not gold text.

    No reference assistant content/tool return is copied. A later user event
    becomes available only after the corresponding natural response and number
    of actual tool returns; e.g. a retry request follows an actual failed call.
    """
    texts=tools=0;events=[]
    for item in wire[2:]:
        if item['role']=='tool':tools+=1
        elif item['role']=='assistant':
            try:value=strict_json(item['content'])
            except ValueError:value=None
            if not isinstance(value,dict) or set(value)!={'call_id','name','arguments'}:texts+=1
        elif item['role']=='user':events.append(dict(content=item['content'],after_assistant_texts=texts,after_tool_results=tools))
    return events


def model_prompt(wire,prefix,encoder):
    messages,mapping=adapt_wire(wire)
    if restore_wire(messages,mapping)!=wire:raise ValueError('live wire adapter lost fields')
    if len(messages)%2!=1 or any(m['role']!=('user' if i%2==0 else 'assistant') for i,m in enumerate(messages)):raise ValueError('live model input is not alternating and user-ended')
    assert_no_task_markers(wire+messages+[dict(content=prefix)])
    prompt=prefix+''.join(('问：' if m['role']=='user' else '答：')+m['content']+'\n' for m in messages)+'答：'
    ids=[0]+list(encoder(prompt))
    return dict(prompt=prompt,prompt_ids=ids,prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                prompt_ids_sha256=digest(ids),messages=messages,wire_messages=copy.deepcopy(wire))


def reference_dependencies(expected,returns,bindings):
    """Post-hoc reference topology only; uncertain equal literals are reviewable.

    Never used by execution or prompt construction. All earlier producers are
    considered, so search->stock->price and two products->sum retain edges.
    """
    edges=[];ambiguous=[]
    for target,call in enumerate(expected):
        binding=bindings[call['name']];kind=binding['operation'];args=call['arguments']
        def edge(source,field,key):edges.append(dict(source_call_index=source,result_field=field,target_call_index=target,argument=key))
        if kind in ('stock','price','reserve'):
            sources=[i for i in range(min(target,len(returns))) if bindings[expected[i]['name']]['operation']=='search' and returns[i].get('ok') and returns[i].get('book_id')==args.get('book_id')]
            if len(sources)==1:edge(sources[0],'book_id','book_id')
            elif len(sources)>1:ambiguous.append(dict(target_call_index=target,reason='multiple matching search results'))
        elif kind in ('add','subtract','multiply'):
            keys=binding['operands'];field='unit_price' if kind=='multiply' else 'value'
            producers=[i for i in range(min(target,len(returns))) if returns[i].get('ok') and field in returns[i]]
            # An explicit two-product reference plan has one operand from each
            # product, including equal products. This is a topology observation.
            if kind=='add' and len(producers)==2 and all(bindings[expected[i]['name']]['operation']=='multiply' for i in producers) and all(args[k]==returns[s][field] for k,s in zip(keys,producers)):
                for key,source in zip(keys,producers):edge(source,field,key)
                continue
            for source in producers:
                matches=[key for key in keys if args[key]==returns[source][field]]
                if len(matches)==1:
                    same=[i for i in producers if returns[i][field]==returns[source][field]]
                    if len(same)==1:edge(source,field,matches[0])
                    else:ambiguous.append(dict(target_call_index=target,reason='multiple equal source results'))
                elif len(matches)>1:ambiguous.append(dict(target_call_index=target,reason='result equals both operands; dependency slot unknown'))
    return edges,ambiguous


def actual_result_binding(expected,ref_returns,calls,actual_returns,bindings):
    edges,ambiguous=reference_dependencies(expected,ref_returns,bindings);checks=[]
    # A uniquely matched independent root call may move before another root.
    # This maps observed plans after execution; it never determines an action.
    dependent={edge['target_call_index'] for edge in edges};source_map={}
    def signature(call):
        binding=bindings[call['name']];args=call['arguments'];operands=binding['operands']
        values=tuple(args[k] for k in operands) if operands else tuple(sorted(args.items()))
        return binding['operation'],values
    sources={edge['source_call_index'] for edge in edges}
    for source in sources:
        if source not in dependent:
            matches=[i for i,c in enumerate(calls) if c['name'] in bindings and signature(c)==signature(expected[source])]
            if len(matches)==1 and sum(signature(expected[i])==signature(expected[source]) for i in sources if i not in dependent)==1:source_map[source]=matches[0]
    for edge in edges:
        source,target=source_map.get(edge['source_call_index'],edge['source_call_index']),edge['target_call_index'];field,key=edge['result_field'],edge['argument']
        aligned=(source<len(calls) and target<len(calls) and source<len(actual_returns) and
                 source<target and calls[source]['name'] in bindings and calls[target]['name'] in bindings and
                 bindings[calls[source]['name']]['operation']==bindings[expected[edge['source_call_index']]['name']]['operation'] and
                 bindings[calls[target]['name']]['operation']==bindings[expected[target]['name']]['operation'])
        if not aligned:
            checks.append(dict(**edge,correct=None,status='unscorable_plan_alignment'));continue
        ref_operands=bindings[expected[target]['name']]['operands'];actual_operands=bindings[calls[target]['name']]['operands']
        if ref_operands is not None and key in ref_operands:key=actual_operands[ref_operands.index(key)]
        actual=actual_returns[source];present=actual.get('ok') and field in actual
        checks.append(dict(**edge,actual_source_call_index=source,actual_argument_key=key,actual_source_result=actual,actual_target_argument=calls[target]['arguments'].get(key),
                           correct=bool(present and key in calls[target]['arguments'] and calls[target]['arguments'][key]==actual[field]),status='checked'))
    known=[x['correct'] for x in checks if x['correct'] is not None]
    if not edges and not ambiguous:status='not_applicable';correct=None
    elif False in known:status='applicable';correct=False
    elif ambiguous or len(known)!=len(checks):status='unscorable_review';correct=None
    else:status='applicable';correct=all(known)
    return dict(correct=correct,status=status,edge_denominator=len(known),edge_pass=sum(known),checks=checks,ambiguous_reference_dependencies=ambiguous,
                scope='post-hoc reference-topology-aligned actual-value consistency; not proof of causal history use')


def reference_score(row,actual_wire,actions,calls,violations,events_remaining,final_stop):
    """Post-hoc only. Reference data cannot select calls or populate live input."""
    reference=row['wire_messages'];expected=[];ref_text=[]
    for item in reference[2:]:
        if item['role']!='assistant':continue
        try:value=strict_json(item['content'])
        except ValueError:value=None
        if isinstance(value,dict) and set(value)=={'call_id','name','arguments'}:expected.append(value)
        else:ref_text.append(item['content'])
    final=actual_wire[-1]['content'] if actual_wire and actual_wire[-1]['role']=='assistant' else None
    selection=len(calls)==len(expected) and all(a['name']==b['name'] for a,b in zip(calls,expected))
    arguments=len(calls)==len(expected) and all(a['arguments']==b['arguments'] for a,b in zip(calls,expected))
    linking=len(calls)==len(expected) and all(a['call_id']==b['call_id'] for a,b in zip(calls,expected));carrier_linkage=True
    for i,item in enumerate(actual_wire):
        if item['role']=='tool':
            try:prior=strict_json(actual_wire[i-1]['content'])
            except (ValueError,IndexError):carrier_linkage=False;continue
            carrier_linkage=carrier_linkage and prior.get('call_id')==item.get('tool_call_id') and prior.get('name')==item.get('name')
    ref_returns=[strict_json(m['content']) for m in reference if m['role']=='tool']
    actual_returns=[strict_json(m['content']) for m in actual_wire if m['role']=='tool']
    schema_map={s['name']:bind_schema(s) for s in row['tool_schemas']}
    flow=actual_result_binding(expected,ref_returns,calls,actual_returns,schema_map)
    for edge in reference_dependencies(expected,ref_returns,schema_map)[0]:
        i=edge['target_call_index'];key=edge['argument']
        linking=linking and i<len(calls) and calls[i]['arguments'].get(key)==expected[i]['arguments'][key]
    stop=final_stop and not events_remaining and not violations and len(calls)<=len(expected)
    final_ok=bool(ref_text) and final==ref_text[-1]
    strict_dialogue=actual_wire==reference
    metrics=dict(selection=selection,arguments=arguments,reference_linking_exact=bool(linking and carrier_linkage),
                 call_result_carrier_linkage=bool(carrier_linkage),actual_result_binding_correct=flow['correct'],strict_final_exact=final_ok,
                 strict_stop=bool(stop),strict_reference_dialogue=strict_dialogue)
    metrics['full_chain']=all(v for k,v in metrics.items() if k!='actual_result_binding_correct') and flow['correct'] is not False and not violations
    plausible=not metrics['full_chain'] and final_ok and stop and not violations
    return metrics,plausible,flow


def run_episode(row,generate,encoder,prefix,world=None,fixtures=None,max_actions=16,max_calls=10,final_stops=('eos','newline')):
    if row.get('capability')!='tools':raise ValueError('tool-authorized benchmark rows only; pure-model math requires its separate evaluator')
    source_wire=row['wire_messages']
    if [m['role'] for m in source_wire[:2]]!=['system','user']:raise ValueError('schema/system and initial user required')
    assert_no_task_markers(source_wire+[dict(content=prefix)])
    context=strict_json(source_wire[0]['content'])
    if context['tools']!=row['tool_schemas']:raise ValueError('schema context metadata drift')
    if world is not None and row.get('source_world_sha256') and digest(world)!=row['source_world_sha256']:raise ValueError('world SHA differs from frozen scene')
    executor=OfflineExecutor(context['tools'],world,fixtures if fixtures is not None else row.get('execution_fixtures'))
    events=copy.deepcopy(row.get('evaluation_user_events',user_events_from_wire(source_wire)))
    for event in events:
        assert_no_task_markers([event])
        if not isinstance(event['content'],str) or not event['content'].strip() or any(type(event[k])!=int or event[k]<0 for k in ('after_tool_results','after_assistant_texts')):
            raise ValueError('invalid external user event clock/content')
    wire=copy.deepcopy(source_wire[:2]);actions=[];calls=[];violations=[];seen_ids=set();texts=results=delivered=0;final_stop=False
    def violate(code,**detail):violations.append(dict(code=code,**detail))
    for index in range(max_actions):
        request=model_prompt(wire,prefix,encoder);request['action_index']=index
        try:output=generate(copy.deepcopy(request))
        except Exception as exc:
            actions.append(dict(**request,raw_output=None,generation_error=dict(type=type(exc).__name__,message=str(exc))))
            violate('generation_error',action=index);break
        action=dict(**request,raw_output=output['text'],raw_generated_ids=output.get('generated_ids'),
                    stop_reason=output.get('stop_reason'),generation=output)
        actions.append(action);raw=output['text'];stop=output.get('stop_reason')
        if not isinstance(raw,str):violate('invalid_model_output_type',action=index);break
        if any(marker in raw for marker in TASK_LABELS):violate('task_marker_output',action=index);break
        if stop not in ('eos','newline'):violate('length_stop' if stop=='length' else 'unsupported_stop',action=index);break
        if not raw.strip() or '\n' in raw or '\r' in raw:violate('empty_or_multiline_output',action=index);break
        wire.append(dict(role='assistant',content=raw))
        if raw.lstrip().startswith('{') or raw.startswith('调用：'):
            try:call=strict_json(raw)
            except ValueError:violate('invalid_call_json',action=index);break
            error=executor.validate(call)
            if error:violate(error,action=index);break
            if call['call_id'] in seen_ids:violate('duplicate_call_id',action=index);break
            if len(calls)>=max_calls:violate('call_limit',action=index);break
            if events and events[0]['after_tool_results']==0:violate('call_before_external_information',action=index)
            seen_ids.add(call['call_id']);calls.append(copy.deepcopy(call));actual=executor.execute(call)
            action.update(call=call,execution_result=dumps(actual),bound_operation=executor.schemas[call['name']]['operation'])
            wire.append(dict(role='tool',name=call['name'],tool_call_id=call['call_id'],content=dumps(actual)));results+=1
            continue
        texts+=1
        if events and texts>=events[0]['after_assistant_texts'] and results>=events[0]['after_tool_results']:
            event=events.pop(0);assert_no_task_markers([event]);wire.append(dict(role='user',content=event['content']))
            action['external_user_event_delivered']=copy.deepcopy(event);delivered+=1;continue
        if events:violate('final_before_external_events',action=index)
        final_stop=stop in final_stops;break
    else:violate('action_limit',limit=max_actions)
    metrics,review,flow=reference_score(row,wire,actions,calls,violations,events,final_stop)
    return dict(id=row['id'],split=row.get('split'),source_row_sha256=digest(row),scoring_contract=SCORING_CONTRACT,metrics=metrics,
                alternative_review_candidate=review,alternative_review_note='Potential alternate wording/order/plan; requires independent semantic review, NOT automatic full-chain credit.' if review else None,
                actual_result_binding=flow,actions=actions,calls=calls,actual_wire_messages=wire,user_events_delivered=delivered,
                user_events_remaining=events,violations=violations,
                stop_contract=dict(actual_final_stops=list(final_stops),actual_intermediate_stops=['eos','newline'],
                    observed=Counter(a.get('stop_reason','generation_error') for a in actions),
                    source_expected_stop=row.get('metadata',{}).get('expected_stop'),
                    source_protocol_final=context.get('protocol',{}).get('final'),
                    source_claim_needs_reconciliation=(any('EOS' in str(claim) and 'newline' not in str(claim).lower()
                        for claim in [row.get('metadata',{}).get('expected_stop'),context.get('protocol',{}).get('final')]) and 'newline' in final_stops),
                    note='Assistant content+newline is supervised each turn; EOS is appended only at whole-dialog end. Newline is never reported as EOS.'),
                scoring_scope='strict frozen reference; tool calculator separate from pure-model math; no gold tool result or assistant history supplied')


class TorchGenerator:
    def __init__(self,model_path,tools_dir,device,max_tokens):
        import torch
        sys.path.insert(0,str(Path(tools_dir).resolve()))
        import torch_gpt
        self.torch=torch;self.tg=torch_gpt;self.device=device;self.max_tokens=max_tokens
        self.cfg,vocabulary,flat=torch_gpt.read_checkpoint(model_path)
        self.encoder=torch_gpt.Encoder(vocabulary)
        self.model=torch_gpt.GPT(self.cfg).to(device=device,dtype=torch.float32);self.model.load_flat(flat);self.model.eval()
    def __call__(self,request):
        torch=self.torch;ids=list(request['prompt_ids']);generated=[];text=[];reason='length'
        if len(ids)+self.max_tokens>self.cfg['context']:raise ValueError('actual prompt plus budget exceeds context; no truncation')
        with torch.no_grad():
            for _ in range(self.max_tokens):
                logits=self.model(torch.tensor([ids],device=self.device))[0,-1]
                token=int(logits.argmax().item());generated.append(token)
                if token==1:reason='eos';break
                if token==self.encoder.ids.get('\n'):reason='newline';break
                if token==0:reason='unexpected_bos';break
                text.append(token);ids.append(token)
        return dict(text=self.encoder.decode(text),generated_ids=generated,stop_reason=reason,
                    generated_tokens=len(generated),dtype='fp32',decoding='greedy')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--model',required=True);ap.add_argument('--data',type=Path,required=True)
    ap.add_argument('--worlds',type=Path,action='append',default=[]);ap.add_argument('--fixtures',type=Path)
    ap.add_argument('--persona',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--tools-dir',type=Path,default=Path('tools'));ap.add_argument('--device',default='cpu')
    ap.add_argument('--max-actions',type=int,default=16);ap.add_argument('--max-calls',type=int,default=10)
    ap.add_argument('--tokens',type=int,default=192);ap.add_argument('--limit',type=int)
    ap.add_argument('--final-stop',choices=('eos','eos-or-newline'),default='eos-or-newline')
    args=ap.parse_args()
    if min(args.max_actions,args.max_calls,args.tokens)<1 or (args.limit is not None and args.limit<1):raise ValueError('positive bounds required')
    args.out.mkdir(parents=True,exist_ok=False);started=now();meta=dict(started_at=started,status='starting',deployment=False,scoring_contract=SCORING_CONTRACT,
          configuration={k:str(v) if isinstance(v,Path) else [str(p) for p in v] if k=='worlds' else v for k,v in vars(args).items()})
    def save_meta():(args.out/'meta.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    save_meta();print('started_at='+started,flush=True)
    try:
        rows=read_jsonl(args.data)
        if args.limit:rows=rows[:args.limit]
        worlds={};fixture_map={}
        for path in args.worlds:
            for world in read_jsonl(path):
                if world['world_id'] in worlds:raise ValueError('duplicate external world ID')
                worlds[world['world_id']]=world
        if args.fixtures:
            for fixture in read_jsonl(args.fixtures):
                if fixture['id'] in fixture_map:raise ValueError('duplicate fixture scene ID')
                fixture_map[fixture['id']]=fixture
        from train_comprehensive_course import persona_prefix
        prefix=persona_prefix(json.loads(args.persona.read_text(encoding='utf-8')))
        files=[args.data,args.persona,Path(args.model),Path(__file__),args.tools_dir/'torch_gpt.py',
               Path(__file__).with_name('build_planning_tools.py'),Path(__file__).with_name('prompt_contract.py'),
               Path(__file__).with_name('train_comprehensive_course.py'),*args.worlds]
        if args.fixtures:files.append(args.fixtures)
        meta['input_sha256']={str(p):sha(p) for p in files};save_meta()
        # The only checkpoint load is the explicitly invoked CLI path. Tests
        # inject a fake generator and use the real OfflineExecutor, no torch.
        generator=TorchGenerator(args.model,args.tools_dir,args.device,args.tokens);meta['status']='running';save_meta()
        counts=Counter();denominators=Counter();binding_statuses=Counter();binding_edges=Counter();observed_stops=Counter();reviews=0;source_stop_conflicts=0
        with (args.out/'episodes.raw.jsonl').open('x',encoding='utf-8') as raw:
            for index,row in enumerate(rows,1):
                world=worlds.get(row.get('source_document_id'));fixture=fixture_map.get(row['id'])
                if row.get('source_world_sha256') and world is None:raise ValueError('required world missing for '+row['id'])
                runtime_row=dict(row,evaluation_user_events=fixture['user_events']) if fixture is not None and 'user_events' in fixture else row
                result=run_episode(runtime_row,generator,generator.encoder.encode,prefix,world,
                    fixture.get('execution_fixtures',{}) if fixture is not None else None,args.max_actions,args.max_calls,
                    ('eos',) if args.final_stop=='eos' else ('eos','newline'))
                raw.write(dumps(result)+'\n');raw.flush()
                counts.update({k:int(v) for k,v in result['metrics'].items() if type(v)==bool})
                denominators.update(k for k,v in result['metrics'].items() if type(v)==bool)
                binding_statuses[result['actual_result_binding']['status']]+=1
                binding_edges.update({k:result['actual_result_binding'][k] for k in ('edge_denominator','edge_pass')});reviews+=result['alternative_review_candidate']
                observed_stops.update(result['stop_contract']['observed']);source_stop_conflicts+=result['stop_contract']['source_claim_needs_reconciliation']
                print(f'episode={index}/{len(rows)} full_chain={result["metrics"]["full_chain"]}',flush=True)
        meta.update(status='finished',finished_at=now(),rows=len(rows),strict_counts=dict(counts),metric_denominators=dict(denominators),
                    actual_result_binding_statuses=dict(binding_statuses),actual_result_binding_edges=dict(binding_edges),alternative_review_candidates=reviews,
                    final_stop_profile=args.final_stop,observed_action_stops=dict(observed_stops),source_stop_claims_requiring_reconciliation=source_stop_conflicts,
                    pure_model_math_credit=False,raw_sha256=sha(args.out/'episodes.raw.jsonl'))
    except BaseException as exc:
        meta.update(status='stopped' if isinstance(exc,KeyboardInterrupt) else 'failed',stopped_at=now(),error_type=type(exc).__name__,error=str(exc));raise
    finally:save_meta();print('finished_at='+now()+' status='+meta['status'],flush=True)


if __name__=='__main__':main()
