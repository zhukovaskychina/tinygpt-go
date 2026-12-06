"""Offline within-source measures; no inference task dispatch."""
import math
from collections import defaultdict

def should_observe_checkpoint(filename,step):
    return step>0 and step%1024==0 and filename==f'course.step{step}.json'

def body_tokens(row):
    messages=row['messages'];selected=row.get('supervised_message_indices')
    if selected is not None and (not selected or len(set(selected))!=len(selected) or any(type(i)!=int or i<0 or i>=len(messages) or messages[i].get('role')!='assistant' for i in selected) or len(messages)-1 not in selected):
        raise ValueError('invalid selected target messages')
    count=sum(len(m['content']) for i,m in enumerate(messages) if m['role']=='assistant' and (selected is None or i in selected))
    if count<1:raise ValueError('no supervised body tokens')
    return count

def learning_scales(rows,eligible,mode,full_mass=.8):
    eligible=list(eligible);n=len(eligible)
    if not n or len(set(eligible))!=n or any(type(i)!=int or not 0<=i<len(rows) for i in eligible):
        raise ValueError('nonempty unique valid eligible indices required')
    result=[0.]*len(rows)
    if mode in ('row','body-token'):
        measure={i:1 if mode=='row' else body_tokens(rows[i]) for i in eligible}
        total=sum(measure.values())
        for i,value in measure.items():result[i]=n*value/total
    elif mode=='poem-work':
        if not isinstance(full_mass,(int,float)) or not math.isfinite(full_mass) or not 0<full_mass<1:
            raise ValueError('full-body share must be finite and strictly between zero and one')
        groups=defaultdict(lambda:[[],[]])
        for i in eligible:
            work=rows[i].get('source_document_id')
            if not isinstance(work,str) or not work:raise ValueError('explicit original work identity required')
            groups[work][0 if rows[i].get('category')=='tang300_recitation' else 1].append(i)
        for full,partial in groups.values():
            if not full or not partial:raise ValueError('each work requires both full recitation and factual questions')
            for indices,mass in ((full,full_mass),(partial,1-full_mass)):
                for i in indices:result[i]=n*mass/(len(groups)*len(indices))
    else:raise ValueError('unknown learning-unit measure')
    if not math.isclose(math.fsum(result),n,rel_tol=1e-12,abs_tol=1e-12) or any(not math.isfinite(result[i]) or result[i]<=0 for i in eligible):
        raise ValueError('invalid normalized source objective mass')
    return result

def coefficient(plan,key,index,scales):
    scale=scales[index]
    if not math.isfinite(scale) or scale<0:raise ValueError('invalid objective scale')
    base=plan.get('row_coefficients',{}).get(key)
    if base is None:base=plan['steps']*plan['pool_weights'][key]/plan['pools'][key]['visits']
    return base*scale

def sample_coefficient(plan,corpora,key,index):
    scales=getattr(corpora[key],'objective_scales',None)
    return plan['row_coefficients'][key] if scales is None else coefficient(plan,key,index,scales)
