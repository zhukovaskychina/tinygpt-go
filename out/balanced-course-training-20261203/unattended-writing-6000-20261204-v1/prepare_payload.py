"""Freeze existing writing jobs for one resident queue; never invokes a model."""
import hashlib,json,shutil,tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
STAGE=HERE/'staging'
REMOTE='/root/autodl-tmp/elementary-balanced-20261203-v1'
DEST=REMOTE+'/unattended-writing-6000-20261204-v1'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def rows(p):return [json.loads(s) for s in Path(p).read_text(encoding='utf-8-sig').splitlines() if s.strip()]
def freeze(p,text):
 p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('x',encoding='utf8',newline='\n') as f:f.write(text)
def pid(j):return j.get('metadata',{}).get('original_work_id') or j['id']
def main():
 sources=[]
 for start in range(1701,3487,100):
  end=min(start+99,3486)
  found=list((ROOT/'data/balanced-writing-v1').glob(f'body-batch-*/{start}-{end}-mechanical-frozen-v1/jobs.body.jsonl'))
  if len(found)!=1:raise ValueError(('missing/ambiguous batch',start,found))
  sources.append((start,end,found[0]))
 batches=[];seen=set();originals=[]
 for index,(start,end,jobs) in enumerate(sources,1):
  rid={1:'0031_writing_v16_second100',2:'0032_writing_v17_first100'}.get(index,f'uw20261204_b{index:02d}')
  qs=list(jobs.parent.glob('student-questions.*.candidate.jsonl'))
  if len(qs)!=1:raise ValueError(('question file',jobs))
  qfile=qs[0];jj=rows(jobs);qq=rows(qfile);qmap={q['parent_document_id']:q for q in qq}
  ids=[pid(j) for j in jj]
  assert len(jj)==end-start+1 and len(qmap)==len(jj) and set(ids)==set(qmap)
  assert not seen.intersection(ids);seen.update(ids)
  local=STAGE/'batches'/rid;local.mkdir(parents=True,exist_ok=False)
  shutil.copyfile(jobs,local/'jobs.jsonl');shutil.copyfile(qfile,local/'original-questions.jsonl')
  qout=[]
  for j in jj:
   q=qmap[pid(j)];assert q['source_card_sha256']==j['metadata']['source_card_sha256']
   assert hashlib.sha256(q['final_question'].encode()).hexdigest()==q['final_question_sha256']
   qout.append(dict(parent_document_id=pid(j),question=q['final_question'],grade=q['grade'],scope_kind=q['artifact_scope'],source_questions_sha256=sha(qfile),original_question_record=q))
  freeze(local/'questions.jsonl',''.join(canon(q)+'\n' for q in qout))
  remotejob=(REMOTE+'/resident-v5-inputs/'+rid+'/jobs.jsonl') if index<=3 else DEST+'/batches/'+rid+'/jobs.jsonl'
  raw=REMOTE+'/resident-v5-omp1-control/'+rid+'.raw.jsonl'
  batches.append(dict(id=rid,jobs=dict(path=remotejob,sha256=sha(jobs)),questions=dict(path=DEST+'/batches/'+rid+'/questions.jsonl',sha256=sha(local/'questions.jsonl')),raw_path=raw,parent_ids=ids))
  originals.append(dict(id=rid,rows=len(jj),jobs=str(jobs),jobs_sha256=sha(jobs),questions=str(qfile),questions_sha256=sha(qfile),source_manifest_sha256=sha(jobs.parent/'manifest.json')))
 assert len(seen)==1786 and len(batches)==18
 baseline=rows(STAGE/'baseline/parents.hash-only.actual4214.jsonl')
 assert len(baseline)==4214 and not seen.intersection(r['parent_id'] for r in baseline)
 code=ROOT/'out/balanced-course-training-20261203/unattended-writing-driver-v2/frozen-code'
 shutil.copytree(code,STAGE/'frozen-code')
 plan=dict(schema='teacher-batch-driver-v1',workspace_root=REMOTE,queue=REMOTE+'/teacher-queue-v5-omp1-control',target_total=6000,baseline=dict(path=DEST+'/baseline/parents.hash-only.actual4214.jsonl',sha256=sha(STAGE/'baseline/parents.hash-only.actual4214.jsonl'),rows=4214),persona=dict(path=DEST+'/baseline/persona.json',sha256=sha(STAGE/'baseline/persona.json')),vocab=dict(path=DEST+'/baseline/run1-vocab.json',sha256=sha(STAGE/'baseline/run1-vocab.json')),encoder_dir=DEST+'/frozen-code',batches=batches,parameters=dict(batch=12,seed=20261204,repetition_penalty=1.05,enable_thinking=False),content_admission='mechanical-only; teacher-distilled-not-independently-content-audited',student_training_started=False,deployment=False)
 freeze(STAGE/'masterplan.json',canon(plan)+'\n')
 freeze(HERE/'source-input-manifest.json',canon(dict(unique_tasks=len(seen),batches=originals,masterplan_sha256=sha(STAGE/'masterplan.json')))+'\n')
 with tarfile.open(HERE/'payload.tar.xz','x:xz',preset=6) as tf:
  for p in sorted(STAGE.rglob('*')):
   if p.is_file():tf.add(p,arcname=p.relative_to(STAGE).as_posix())
 print(canon(dict(tasks=len(seen),batches=len(batches),masterplan_sha256=sha(STAGE/'masterplan.json'),payload_sha256=sha(HERE/'payload.tar.xz'),payload_bytes=(HERE/'payload.tar.xz').stat().st_size)))
if __name__=='__main__':main()
