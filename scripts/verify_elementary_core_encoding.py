"""CPU-only integration through the frozen student's real encoder; no training."""
import argparse,collections,hashlib,importlib,json,sys
from pathlib import Path

REPO=Path(__file__).resolve().parents[1]
def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for block in iter(lambda:f.read(1<<20),b''):h.update(block)
 return h.hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--data',type=Path,required=True);ap.add_argument('--math-source',type=Path);ap.add_argument('--context-source',type=Path);ap.add_argument('--out',type=Path,required=True);args=ap.parse_args()
 if args.out.exists():raise FileExistsError(args.out)
 frozen=REPO/'out/elementary-learning-unit-repair-20261205-v1';reference=REPO/'out/elementary-training-prep-20261204-v1/reference'
 sys.path[:0]=[str(frozen/'scripts'),str(frozen/'tools')]
 trainer=importlib.import_module('train_comprehensive_course');target=importlib.import_module('context8k_runtime').targeted_encoding
 from core_literal_slots import with_literal_slots
 trainer.annotate_critical=with_literal_slots(trainer.annotate_critical)
 vocabpath=reference/'vocabulary.json';personapath=reference/'persona.json'
 vocab=json.loads(vocabpath.read_text(encoding='utf8'));assert isinstance(vocab,str) and len(set(vocab))==len(vocab)==5188
 encoder={c:i+2 for i,c in enumerate(vocab)};decoder={v:k for k,v in encoder.items()};prefix=trainer.persona_prefix(json.loads(personapath.read_text(encoding='utf8')))
 source_dirs=dict(math=args.math_source or args.data/'math',context=args.context_source or args.data/'context')
 paths=[folder/(split+'.jsonl') for folder in source_dirs.values() for split in ('train','dev','sealed')]
 if not paths:raise ValueError('no full partitions')
 dependencies=[Path(__file__),REPO/'scripts/core_literal_slots.py',vocabpath,personapath,*sorted((frozen/'scripts').glob('*.py'))]
 before={str(p.resolve()):sha(p) for p in paths+dependencies};ids=set();questions={};parents={};reports=[];totals=collections.Counter();failures=[]
 for path in paths:
  counts=collections.Counter();caps=collections.Counter();maximum=0
  for lineno,line in enumerate(path.read_text(encoding='utf8').splitlines(),1):
   row=json.loads(line);rid=row['id'];assert rid not in ids,(path,lineno,'duplicate id');ids.add(rid)
   declared_split=row['split'];split={'opened-dev':'dev'}.get(declared_split,declared_split);assert split==path.stem
   world=row['fact_id'];assert parents.setdefault(world,split)==split,'fact split leak'
   question=tuple(m['content'] for m in row['messages'] if m['role']=='user')
   prior=questions.setdefault(question,(split,world));assert prior==(split,world),'question leak/collision'
   encoded,mask,aux,stop=target(trainer.encode_dialog,row,encoder,prefix)
   assert encoded[0]==0 and encoded[-1]==1 and len(encoded)==len(mask)
   assert len(encoded)-1<=8192 and stop[-1]==len(encoded)-1 and mask[-1]==1
   cursor=1+len(prefix);selected=row.get('supervised_message_indices');expected=[];expected_stop=[]
   assert mask[:cursor]==bytes(cursor)
   for index,message in enumerate(row['messages']):
    content=message['content'];cursor+=2;length=len(content)+1;supervised=index%2==1 and (selected is None or index in selected)
    assert ''.join(decoder[c] for c in encoded[cursor:cursor+len(content)])==content
    assert mask[cursor:cursor+length]==bytes([int(supervised)])*length
    if supervised:expected.extend(range(cursor,cursor+length));expected_stop.append(cursor+length-1)
    cursor+=length
   expected.append(len(encoded)-1);expected_stop.append(len(encoded)-1)
   assert sum(mask)==len(expected) and stop==expected_stop and all(mask[i] for i in aux)
   crit=trainer.critical_mask(trainer.annotate_critical(row),prefix,len(encoded));assert all(not bit or mask[i] for i,bit in enumerate(crit))
   counts['rows']+=1;counts['actual_tokens']+=len(encoded);counts['supervised_tokens']+=sum(mask);counts['body_tokens']+=sum(mask)-len(stop);counts['answer_tokens']+=len(aux);counts['critical_tokens']+=sum(crit);counts['stop_tokens']+=len(stop);maximum=max(maximum,len(encoded)-1);caps[row['capability']]+=1
  reports.append(dict(path=str(path.resolve()),sha256=before[str(path.resolve())],counts=dict(counts),capabilities=dict(caps),maximum_input_tokens=maximum,actual_task_labels=0,oov=0));totals.update(counts)
 assert before=={p:sha(p) for p in before},'source changed during verification'
 args.out.mkdir(parents=True)
 report=dict(scope='Prepared-source encoding integration only; source text validators, split support gates and model behavior are separate. No student updates.',data=str(args.data.resolve()),source_directories={k:str(v.resolve()) for k,v in source_dirs.items()},encoder=str(Path(trainer.__file__).resolve()),vocabulary_characters=len(vocab),vocabulary_ids=len(vocab)+2,context=8192,files=reports,totals=dict(totals),frozen_dependencies=before,training_ready=False,deployment=False)
 with (args.out/'report.json').open('x',encoding='utf8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
 print(json.dumps(dict(report=str(args.out/'report.json'),sha256=sha(args.out/'report.json'),totals=dict(totals)),ensure_ascii=False))
if __name__=='__main__':main()
