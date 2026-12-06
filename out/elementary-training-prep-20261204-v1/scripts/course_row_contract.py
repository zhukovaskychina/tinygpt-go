"""Canonical source-row adapter. Metadata never enters model-visible messages."""
import copy
import hashlib
import json
import re
from pathlib import Path

SCHEMA='tinygpt-course-row-v1'
POOLS={'essay','dialogue','user_state','reading','knowledge','poetry','math','reasoning','tools','cot'}
TASK_LABELS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return hashlib.sha256(canonical(x).encode('utf-8')).hexdigest()
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def normalize_text(text):
    """Return single-line text, reversible edits and old->new Unicode offsets."""
    if not isinstance(text,str):raise ValueError('content must be string')
    if '\n' not in text and '\r' not in text and not any(marker in text for marker in TASK_LABELS):
        if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]',text):raise ValueError('unsupported control character')
        if not text.strip():raise ValueError('normalization yielded empty message')
        return text,[],list(range(len(text)+1))
    parts=[];edits=[];positions=[0]*(len(text)+1);i=0;n=0
    while i<len(text):
        positions[i]=n;marker=next((m for m in TASK_LABELS if text.startswith(m,i)),None)
        if marker:
            before=marker;after=''
        elif text.startswith('\r\n',i):before='\r\n';after=' '
        elif text[i] in '\r\n':before=text[i];after=' '
        else:
            if ord(text[i])<32 and text[i]!='\t':raise ValueError('unsupported control character')
            parts.append(text[i]);n+=1;i+=1;positions[i]=n;continue
        edits.append({'source_start':i,'source_end':i+len(before),'target_start':n,'target_end':n+len(after),'before':before,'after':after})
        for j in range(i,i+len(before)):positions[j]=n
        parts.append(after);n+=len(after);i+=len(before);positions[i]=n
    result=''.join(parts)
    if not result.strip():raise ValueError('normalization yielded empty message')
    return result,edits,positions

def undo_text(text,edits):
    for edit in reversed(edits):
        a,b=edit['target_start'],edit['target_end']
        if text[a:b]!=edit['after']:raise ValueError('normalization ledger mismatch')
        text=text[:a]+edit['before']+text[b:]
    return text

def adapt_wire(wire):
    if [m['role'] for m in wire[:2]]!=['system','user']:raise ValueError('tool wire requires system/user prefix')
    messages=[{'role':'user','content':canonical({'schema_context':wire[0]['content'],'user_message':wire[1]['content']})}]
    mapping=[{'wire_role':'system+user','wire_indices':[0,1],'carrier':'schema-user-v1'}]
    for i,m in enumerate(wire[2:],2):
        if m['role']=='tool':
            messages.append({'role':'user','content':canonical({'tool_result':m['content'],'tool_call_id':m['tool_call_id'],'name':m['name']})})
            mapping.append({'wire_role':'tool','wire_indices':[i],'carrier':'tool-result-v1'})
        elif m['role'] in ('user','assistant'):
            messages.append({'role':m['role'],'content':m['content']});mapping.append({'wire_role':m['role'],'wire_indices':[i],'carrier':'identity'})
        else:raise ValueError('unexpected wire role')
    return messages,mapping

def restore_wire(messages,mapping):
    if len(messages)!=len(mapping):raise ValueError('adapter map length')
    result=[]
    for message,binding in zip(messages,mapping):
        if binding['carrier']=='schema-user-v1':
            value=json.loads(message['content']);result.extend([{'role':'system','content':value['schema_context']},{'role':'user','content':value['user_message']}])
        elif binding['carrier']=='tool-result-v1':
            value=json.loads(message['content']);result.append({'role':'tool','content':value['tool_result'],'tool_call_id':value['tool_call_id'],'name':value['name']})
        elif binding['carrier']=='identity':result.append(dict(message))
        else:raise ValueError('unknown adapter carrier')
    return result

def validate_wire(wire):
    pending=None;ids=set()
    for m in wire[2:]:
        if m['role']=='assistant':
            if pending:raise ValueError('assistant before tool result')
            if m['content'].lstrip().startswith('{'):
                value=json.loads(m['content'])
                if set(value)=={'call_id','name','arguments'}:
                    if not isinstance(value['call_id'],str) or value['call_id'] in ids or not isinstance(value['arguments'],dict):raise ValueError('invalid call id/args')
                    ids.add(value['call_id']);pending=value
        elif m['role']=='tool':
            if not pending or m['tool_call_id']!=pending['call_id'] or m['name']!=pending['name']:raise ValueError('tool result identity mismatch')
            pending=None
        elif m['role']=='user' and pending:raise ValueError('user before tool result')
    if pending:raise ValueError('unfinished tool result')

def checked_messages(messages):
    if not messages or len(messages)%2:raise ValueError('complete user/assistant pairs required')
    for i,m in enumerate(messages):
        if set(m)!={'role','content'} or m['role']!=('user' if i%2==0 else 'assistant'):raise ValueError('model role/fields')
        if not isinstance(m['content'],str) or not m['content'].strip() or '\n' in m['content'] or '\r' in m['content']:raise ValueError('empty/multiline content')
        if any(label in m['content'] for label in TASK_LABELS):raise ValueError('task marker in model input/target')

def convert(raw,source,line):
    pool=source.get('pool') or raw.get('capability') or raw.get('subject')
    pool={'chat':'dialogue','mathematics':'math'}.get(pool,pool)
    category=raw.get('category') or raw.get('family') or source.get('category') or pool
    if str(category) in source.get('category_pool_map',{}):pool=source['category_pool_map'][str(category)]
    if pool not in POOLS:raise ValueError('unknown pool: '+str(pool))
    metadata=copy.deepcopy(raw.get('metadata') or {});changes=[]
    original=raw.get('messages');wire=None
    if pool=='tools':
        if not raw.get('wire_messages'):raise ValueError('tools require explicit wire, not guessed carriers')
        wire=copy.deepcopy(raw['wire_messages'])
        for i,m in enumerate(wire):
            before=m['content'];m['content'],edits,_=normalize_text(before)
            if undo_text(m['content'],edits)!=before:raise ValueError('wire roundtrip')
            if m['role']=='assistant' and before.lstrip().startswith('{'):
                if json.loads(before)!=json.loads(m['content']):raise ValueError('normalization changed structured call values')
            if edits:changes.append({'wire_index':i,'edits':edits})
        validate_wire(wire);messages,mapping=adapt_wire(wire)
        if restore_wire(messages,mapping)!=wire:raise ValueError('tool adapter loss')
        metadata.update(adapter='lossless-go-carriers-v1',adapter_map=mapping,tool_role_preserved=True)
    else:
        if not isinstance(original,list):raise ValueError('messages required')
        messages=[]
        for i,m in enumerate(original):
            value,edits,_=normalize_text(m['content']);messages.append({'role':m['role'],'content':value})
            if undo_text(value,edits)!=m['content']:raise ValueError('text roundtrip')
            if edits:changes.append({'message_index':i,'edits':edits})
    checked_messages(messages)
    parent=raw.get('source_document_id') or raw.get('parent_document_id') or raw.get('document_id') or raw.get('original_work_id') or raw.get('scene_id')
    if not parent:parent='source-row:'+source['sha256']+':'+str(line)
    fact=raw.get('fact_id') or raw.get('fact_scene') or raw.get('fact_identity')
    if not fact:
        fact='visible-inputs:'+digest([m['content'] for m in messages if m['role']=='user'])
        metadata['fact_binding_kind']='visible-input-sequence-hash; not certified independent facts'
    origin=raw.get(source.get('origin_field','source_origin_class'),source.get('replay_class','unknown'))
    if origin not in ('old','new','unknown'):origin='unknown'
    mode=source.get('format') or raw.get('format') or metadata.get('format') or metadata.get('teaching_mode')
    if pool=='tools':mode='tool'
    elif pool in ('dialogue','user_state'):mode='dialogue'
    elif mode in ('short_trace','short-explanation'):mode='trace'
    elif mode not in ('direct','trace','proof'):mode='direct'
    quality=raw.get('quality_status') or raw.get('content_quality_status') or source.get('quality_status') or 'source status retained; semantic quality not inferred from conversion'
    result={'schema':SCHEMA,'id':pool+':'+digest(messages),'capability':pool,'subject':'mathematics' if pool=='math' else 'chat' if pool=='dialogue' else pool,'category':str(category),'format':mode,'messages':messages,'source_document_id':str(parent),'fact_id':str(fact),'source_origin_class':origin,'split':'unassigned','quality_status':quality,'training_ready':False,'deployment':False,'metadata':metadata,'provenance':{'source_path':str(Path(source['path']).resolve()),'source_sha256':source['sha256'],'source_line':line,'source_record_sha256':digest(raw),'source_original_id':raw.get('id') or raw.get('row_id'),'source_split':raw.get('split'),'source_wire_sha256':digest(raw['wire_messages']) if raw.get('wire_messages') else None,'normalization_applied':bool(changes)}}
    if wire is not None:result['wire_messages']=wire
    for field in ('answer','unit','answer_unit'):
        if field in raw:result[field]=copy.deepcopy(raw[field])
    if raw.get('answer_spans'):
        spans=[]
        for span in raw['answer_spans']:
            index=span['message_index'];before=original[index]['content'];after,_,offsets=normalize_text(before)
            if after!=messages[index]['content']:raise ValueError('answer span source no longer matches adapter')
            start,end=offsets[span['start']],offsets[span['end']]
            if before[span['start']:span['end']]!=after[start:end]:raise ValueError('normalization changed answer span value')
            spans.append({'message_index':index,'start':start,'end':end})
        result['answer_spans']=spans
    elif source.get('terminal_answer_marker') and pool in source.get('terminal_answer_pools',POOLS):
        marker=source['terminal_answer_marker'];text=messages[-1]['content'];start=text.rfind(marker)
        if start<0:raise ValueError('verified source missing terminal answer marker')
        start+=len(marker)
        while start<len(text) and text[start] in ' \t':start+=1
        end=len(text.rstrip('。.!！?？ \t'))
        if start>=end:raise ValueError('empty annotated terminal answer')
        result['answer_spans']=[{'message_index':len(messages)-1,'start':start,'end':end}]
        metadata['answer_span_binding']='explicit verified-source descriptor marker; no solving or source-quality promotion'
    return result,changes
