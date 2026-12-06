import json,pathlib,hashlib,collections
B=pathlib.Path('data/balanced-writing-v1');H=lambda s:hashlib.sha256(s.encode()).hexdigest();F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
np=B/'natural-query-followup3-crossbatch-v1/pairs.actual3.candidate.jsonl';rp=B/'natural-query-followup3-crossbatch-independent-v1/reviews.actual3.jsonl'
assert F(np)=='bd42e6a0a067567e6ff657d1a1d7612f34f10d1c4b299ae42d289a1413880035';assert F(rp)=='7a721cc1c14df5c0ddbb21cbe3a4b1ee26faae2cc586c834606bbba4b3e15e4c'
new={x['parent_document_id']:x for x in read(np)};nr={x['parent_document_id']:(i,x) for i,x in enumerate(read(rp),1)}
jobs=[('body-batch-v9','third100-natural-query91-candidate-v1/pairs.actual91.candidate.jsonl','third100-natural-query91-independent-v1/reviews.actual91.jsonl','third100-natural-query91-reviewed-v2',91,89),('body-batch-v10','natural-query97-candidate-v1/pairs.actual97.candidate.jsonl','natural-query97-joint-independent-v1/reviews.actual97.joint.jsonl','natural-query97-reviewed-v2',97,96)]
for batch,cp,op,dest,n,orig_n in jobs:
 C=B/batch/cp;R=B/batch/op;cs={x['parent_document_id']:x for x in read(C)};rs=read(R);out=[];o=0
 assert len(cs)==len(rs)==n
 for line,v in enumerate(rs,1):
  parent=v['parent_document_id'];old=cs[parent];assert v['full_actual_pair']==old
  if v['decision']=='accepted':x=old;receipt=R;ri=line;review=v;o+=1
  else:
   assert v['decision']=='minor';x=new[parent];ri,review=nr[parent];receipt=rp;assert review['decision']=='accepted' and review['full_original_candidate']==x and review['full_question_body_actually_read'];assert x['body_raw']==old['body_raw'];assert x['prior_question_sha256']==old['question_sha256']
  assert H(x['question'])==x['question_sha256']==review['question_sha256'];assert H(x['body_raw'])==x['body_raw_sha256']==review.get('raw_body_sha256',review.get('body_raw_sha256'));assert H(x['derived_single_paragraph_body'])==x['derived_single_paragraph_sha256']==review.get('derived_body_sha256',review.get('derived_single_paragraph_sha256'));assert x['messages']==[dict(role='user',content=x['question']),dict(role='assistant',content=x['derived_single_paragraph_body'])]
  y=dict(x);y.update(query_review_pass=True,pair_review_pass=True,query_independently_reviewed=True,training_ready=False,deployment=False,new_parent_count=0,query_body_approval_receipt=dict(file=str(receipt),sha256=F(receipt),line=ri,parent_document_id=parent,question_sha256=x['question_sha256'],body_raw_sha256=x['body_raw_sha256'],derived_single_paragraph_sha256=x['derived_single_paragraph_sha256']),body_approval_inheritance='exact prior body identity retained; original and edited receipts remain separate')
  if batch=='body-batch-v10':y['latest_joint_body_review']=v['body_review']
  assert not any(tag in m['content'] for tag in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】') for m in y['messages']);out.append(y)
 assert o==orig_n and len(out)==n;D=B/batch/dest;D.mkdir();p=D/f'pairs.actual{n}.content-and-query-reviewed.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in sorted(out,key=lambda x:x['sequence'])),encoding='utf-8')
 manifest=dict(rows=n,parents=n,original_question_acceptances=o,followup_question_acceptances=n-o,sha256=F(p),source_sha256={str(q):F(q) for q in [C,R,np,rp]},body_changes_in_this_merge=0,six_task_marker_count=0,formal_training_ready=0,global_near_duplicate_review_complete=False,exposure_frozen=False,student_Go_encoding_verified=False)
 (D/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8');print(batch,n,F(p))
