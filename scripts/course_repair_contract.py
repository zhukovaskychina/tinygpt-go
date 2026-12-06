"""Offline curriculum coefficient and wire repairs. No runtime task routing."""
import copy
import json
import math
import re

LABELS=('是','否','无法确定')
PROTOCOL={'call':'{"call_id":"c1","name":"工具名称","arguments":{}}',
          'parameters':'所有列出参数必填且不许多余键',
          'final':'用自然中文答复并结束当前回复，不再调用',
          'environment':'离线模拟，无外部操作'}


def balanced_class_weights(old_counts,old_weight,new_counts,total_weight):
    """Return new global class masses, accounting for old binary replay first."""
    if set(old_counts)!=set(LABELS) or set(new_counts)!=set(LABELS):
        raise ValueError('all three explicit classes required')
    if any(type(x)!=int or x<0 for x in [*old_counts.values(),*new_counts.values()]):
        raise ValueError('nonnegative integer inventories required')
    if not 0<=old_weight<total_weight<=1 or not sum(old_counts.values()):
        raise ValueError('invalid source weights/inventory')
    result={label:total_weight/3-old_weight*old_counts[label]/sum(old_counts.values()) for label in LABELS}
    if any(value<=0 or not new_counts[label] for label,value in result.items()):
        raise ValueError('target class mass impossible with fixed old contribution or missing new class')
    if not math.isclose(sum(result.values()),total_weight-old_weight,abs_tol=1e-12):
        raise AssertionError('class accounting drift')
    return result


def canonical_tool_row(original):
    from build_planning_tools import adapt_wire,restore_wire,dumps
    row=copy.deepcopy(original)
    wire=row.get('wire_messages')
    if wire is None:
        wire=restore_wire(row['messages'],row['metadata']['adapter_map'])
    wire=copy.deepcopy(wire)
    context=json.loads(wire[0]['content'])
    if wire[0]['role']!='system' or not isinstance(context.get('tools'),list):
        raise ValueError('explicit registry required')
    prior=context.get('protocol');context['protocol']=copy.deepcopy(PROTOCOL)
    wire[0]['content']=dumps(context)
    row['wire_messages']=wire
    row['messages'],mapping=adapt_wire(wire)
    metadata=row.setdefault('metadata',{})
    metadata['adapter_map']=mapping
    metadata['expected_stop']='eos_or_newline_response_boundary'
    metadata.setdefault('canonical_protocol_source',prior)
    metadata['student_protocol']='course-tools-canonical-v3'
    if restore_wire(row['messages'],mapping)!=wire:
        raise AssertionError('wire fields lost')
    return row


def critical_mask(row,prefix,encoded_length):
    """Offsets are explicit Unicode assistant spans, never inferred from labels."""
    offsets={};cursor=1+len(prefix)
    for index,message in enumerate(row['messages']):
        cursor+=2;offsets[index]=cursor;cursor+=len(message['content'])+1
    if cursor+1!=encoded_length:raise ValueError('encoder boundary length differs')
    result=bytearray(encoded_length)
    for span in row.get('critical_spans',[]):
        index,start,end=(span[k] for k in ('message_index','start','end'))
        if any(type(x)!=int for x in (index,start,end)) or index<0 or index>=len(row['messages']) or row['messages'][index]['role']!='assistant':
            raise ValueError('critical span must reference assistant')
        if not 0<=start<end<=len(row['messages'][index]['content']):
            raise ValueError('critical offsets invalid')
        for position in range(offsets[index]+start,offsets[index]+end):result[position]=1
    return result


def annotate_critical(row):
    """Deterministic OFFLINE target-slot annotation; student text is unchanged."""
    row=copy.copy(row)
    spans=[]
    selected=row.get('supervised_message_indices')
    entities=list(row.get('metadata',{}).get('entities',[]))+list(row.get('metadata',{}).get('critical_values',[]))
    if row.get('wire_messages'):
        context=json.loads(row['wire_messages'][0]['content'])
        entities += [schema['name'] for schema in context.get('tools',[])]
    # Legacy symbolic entities and numeric operands/results are observable slots.
    entities=list(entities)+re.findall(r'[甲乙丙丁戊己庚辛壬癸]{1,4}',row['messages'][0]['content'])
    pattern=re.compile(r'\d+(?:\.\d+)?|'+ '|'.join(re.escape(x) for x in sorted(set(entities),key=len,reverse=True))) if entities else re.compile(r'\d+(?:\.\d+)?')
    for index,message in enumerate(row['messages']):
        if message['role']!='assistant' or selected is not None and index not in selected:continue
        content=message['content']
        for match in pattern.finditer(content):
            spans.append(dict(message_index=index,start=match.start(),end=match.end()))
    row['critical_spans']=spans
    return row


def critical_tensor(torch,corpora,samples,x,device):
    result=torch.zeros_like(x,dtype=torch.bool,device='cpu')
    for row,(key,index) in enumerate(samples):
        corpus=corpora[key];stored=getattr(corpus,'critical',None)
        if stored is not None:
            a,b=corpus.offsets[index:index+2]
            result[row,:b-a-1]=torch.tensor(stored[a+1:b],dtype=torch.bool)
    return result.to(device)
