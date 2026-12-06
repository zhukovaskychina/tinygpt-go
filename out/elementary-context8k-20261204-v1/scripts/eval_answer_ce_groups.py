"""Real greedy group panel and answer-character CE; no student optimization."""
import collections,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'reference/eval-tools'))
import torch,torch_gpt as tg
from eval_units_contract import generate_with_stops,now,sha
from train_comprehensive_course import encode_dialog,persona_prefix
from score_baseline_oracles import judge,final_answer
from validate_rule_expansion import text_reasoning,validate_row
def main():
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--model',required=True);ap.add_argument('--out',required=True);args=ap.parse_args()
    out=Path(args.out);out.mkdir();started=now();torch.set_num_threads(4)
    cfg,vocab,flat=tg.read_checkpoint(args.model);model=tg.GPT(cfg).cuda().eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab);table={c:i+2 for i,c in enumerate(vocab)};prefix=persona_prefix(json.loads((ROOT/'reference/persona.json').read_text()))
    ce_records=[];group_records=[]
    for filename,kind in [('reasoning.generalization.jsonl','retention-reasoning'),('cot.generalization.jsonl','retention-cot'),('../reasoning.opened-groups102.jsonl','opened-groups')]:
        path=ROOT/'evaluation/retention'/filename;rows=[json.loads(s) for s in path.read_text(encoding='utf-8').splitlines()]
        expected=[]
        for r in rows:
            q=r['messages'][0]['content'];a=r['messages'][-1]['content'];label=text_reasoning(q)['value'] if kind=='opened-groups' else judge(q)['value']
            start=a.rfind('答案：')+3 if '答案：' in a else 0;end=len(a.rstrip('。.!！ '))
            if a[start:end]!=label:raise ValueError('answer CE reference does not match independent oracle')
            expected.append(label);r['answer_spans']=[dict(message_index=1,start=start,end=end)]
        for i in range(0,len(rows),16):
            chunk=rows[i:i+16];encoded=[encode_dialog(r,table,prefix) for r in chunk];width=max(len(e[0]) for e in encoded)-1
            ids=torch.ones((len(chunk),width),dtype=torch.long,device='cuda')
            for j,(seq,_,_,_) in enumerate(encoded):ids[j,:len(seq)-1]=torch.tensor(seq[:-1],device='cuda')
            with torch.inference_mode():logits=model(ids)
            for j,(seq,_,spans,_) in enumerate(encoded):
                positions=torch.tensor([x-1 for x in spans],device='cuda');gold=torch.tensor([seq[x] for x in spans],device='cuda')
                ce=torch.nn.functional.cross_entropy(logits[j,positions].float(),gold).item()
                ce_records.append(dict(panel=kind,index=i+j,label=expected[i+j],answer_character_ce=ce,characters=len(spans)))
        if kind=='opened-groups':
            prompts=[[0]+enc.encode(prefix+'问：'+r['messages'][0]['content']+'\n答：') for r in rows]
            generated=generate_with_stops(torch,tg,model,enc,prompts,128,'cuda',32)
            for r,label,g in zip(rows,expected,generated):
                try:
                    # For rule proofs every claimed graph edge is independently checked.
                    check=dict(r);check['messages']=[r['messages'][0],{'role':'assistant','content':g['text']}];check['answer']=g['text'].split('答案：')[-1]
                    validate_row(check);content=True
                except (ValueError,KeyError,SyntaxError,ZeroDivisionError):content=False
                direct=g['text'].strip().rstrip('。')==label
                final=g['text'].rsplit('答案：',1)[-1].strip().rstrip('。')==label
                group_records.append(dict(id=r['id'],scene_id=r['scene_id'],expected=label,question=r['messages'][0]['content'],**g,final_correct=final,content_correct=content,strict_format_and_stop=bool(content and g['stop'] in ('eos','newline'))))
    groups=collections.defaultdict(list)
    for r in group_records:groups[r['scene_id']].append(r)
    summary={'started_at':started,'finished_at':now(),'model_sha256':sha(args.model),'deployment':False,'student_updates':0,'ce':{},'opened_group_panel':{'rows':len(group_records),'groups':len(groups),'all_three_final_correct':sum(all(r['final_correct'] for r in rs) for rs in groups.values()),'all_three_content_correct':sum(all(r['content_correct'] for r in rs) for rs in groups.values()),'strict_format_and_stop_correct':sum(r['strict_format_and_stop'] for r in group_records)}}
    for panel in sorted({r['panel'] for r in ce_records}):
        summary['ce'][panel]={label:sum(r['answer_character_ce'] for r in ce_records if r['panel']==panel and r['label']==label)/sum(r['panel']==panel and r['label']==label for r in ce_records) for label in ('是','否','无法确定')}
    for filename,data in [('answer-ce.raw.jsonl',ce_records),('groups.raw.jsonl',group_records)]:
        (out/filename).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in data),encoding='utf-8')
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':main()
