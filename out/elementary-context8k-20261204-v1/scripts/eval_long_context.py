"""Opened long-context controls with answer-length-independent input budgets.

Supplied conversation history, not a free-running multi-turn interaction.
Tool probe scores only the first response, not a complete execution chain.
"""
import argparse,copy,json,re,sys,time
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OLD=ROOT.parent/'elementary-training-prep-20261204-v1'
sys.path.insert(0,str(OLD/'reference/eval-tools'))
import torch,torch_gpt as tg
from eval_units_contract import generate_with_stops,now
from train_comprehensive_course import persona_prefix
from course_row_contract import canonical,sha,adapt_wire,digest
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--model',required=True);ap.add_argument('--out',type=Path,required=True);args=ap.parse_args();args.out.mkdir();started=now();torch.set_num_threads(4)
    cfg,vocab,flat=tg.read_checkpoint(args.model);model=tg.GPT(cfg).cuda().eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab);prefix=persona_prefix(json.loads((ROOT/'reference/persona.json').read_text()));cases=[]
    for cap in ('reading','user_state','tools'):
        rows=[json.loads(s) for s in (ROOT/'long-course-v2'/(cap+'.opened-dev.jsonl')).read_text(encoding='utf-8').splitlines()]
        if cap=='tools':rows=[r for tier in (2048,4096,6144,8192) for r in [x for x in rows if x['metadata']['length_inputs']==tier][:2]]
        for source in rows:
            row=copy.deepcopy(source);reserve=192 if cap=='tools' else 32;history=row['messages'][:1] if cap=='tools' else row['messages'][:-1];expected=row['messages'][1 if cap=='tools' else -1]['content']
            def prompt():return [0]+enc.encode(prefix+''.join(('问：' if m['role']=='user' else '答：')+m['content']+'\n' for m in history)+'答：')
            delta=row['metadata']['length_inputs']-reserve-len(prompt())
            if cap=='tools':
                context=json.loads(row['wire_messages'][0]['content']);old=context['registry_note'];new_size=len(old)+delta
                if new_size<1:raise ValueError('cannot normalize registry identifier without changing facts')
                context['registry_note']=''.join(str((j*3+7)%10) for j in range(new_size));row['wire_messages'][0]['content']=canonical(context);messages,_=adapt_wire(row['wire_messages']);history=messages[:1]
            else:
                old=re.search(r'本册编号：(\d+)。',history[0]['content']);target=len(old[1])+delta
                if target<1:raise ValueError('cannot normalize unqueried identifier')
                history[0]['content']=history[0]['content'][:old.start(1)]+''.join(str((j*7+3)%10) for j in range(target))+history[0]['content'][old.end(1):]
            ids=prompt()
            if len(ids)!=row['metadata']['length_inputs']-reserve:raise ValueError('prompt budget normalization failed')
            cases.append({'id':row['id'],'capability':cap,'context_tier':row['metadata']['length_inputs'],'prompt':ids,'maximum':reserve,'expected':expected,'provided_history':history,'source_row_sha256':digest(source)})
    output=[]
    for maximum in (32,192):
        selected=sorted((r for r in cases if r['maximum']==maximum),key=lambda r:len(r['prompt']))
        for start in range(0,len(selected),8):
            chunk=selected[start:start+8];actual=generate_with_stops(torch,tg,model,enc,[r['prompt'] for r in chunk],maximum,'cuda',8)
            for row,generated in zip(chunk,actual):
                def norm(t):return re.sub(r'[\s。！!，,：:；;]','',t.rsplit('答案：',1)[-1])
                strict=norm(generated['text'])==norm(row['expected']);binding=None
                if row['capability']=='tools':
                    try:
                        gold=json.loads(row['expected']);pred=json.loads(generated['text']);binding=(set(pred)=={'call_id','name','arguments'} and isinstance(pred['call_id'],str) and bool(pred['call_id']) and pred['name']==gold['name'] and pred['arguments']==gold['arguments'])
                    except (ValueError,TypeError,KeyError):pass
                output.append({k:v for k,v in row.items() if k!='prompt'}|generated|{'prompt_tokens':len(row['prompt']),'strict_reference_match':strict,'first_call_name_and_arguments_correct':binding,'semantic_review_required':not strict})
            print('evaluated='+str(len(output))+'/'+str(len(cases)),flush=True)
    groups=defaultdict(list)
    for r in output:groups[r['capability']+'|'+str(r['context_tier'])].append(r)
    summary={'started_at':started,'finished_at':now(),'model_sha256':sha(args.model),'scope':'opened controls; supplied history; tools first-response binding only','input_budget_policy':'Unqueried identifier adjusted to a fixed prompt budget with 32/192 remaining positions independent of target answer length. Original training data are unchanged.','cells':{k:{'rows':len(v),'strict_reference_matches':sum(r['strict_reference_match'] for r in v),'first_call_binding_pass':sum(r['first_call_name_and_arguments_correct'] is True for r in v),'length_cap_rows':sum(r['stop']=='length_cap' for r in v)} for k,v in groups.items()},'semantic_gate_score':None,'deployment':False}
    (args.out/'raw.jsonl').write_text(''.join(canonical(r)+'\n' for r in output),encoding='utf-8');(args.out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(canonical(summary),flush=True)
if __name__=='__main__':main()
