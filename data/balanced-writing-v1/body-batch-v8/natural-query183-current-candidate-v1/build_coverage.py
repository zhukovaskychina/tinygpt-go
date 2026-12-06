"""One current body/one authored question, approval identity snapshot only."""
import hashlib,json
from pathlib import Path
from datetime import datetime
BASE=Path(__file__).resolve().parent
def sha(v):return hashlib.sha256(v if isinstance(v,bytes) else v.encode()).hexdigest()
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def rows(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
first=BASE/'first92-frozen-v1/questions.actual.candidate.jsonl'
last=BASE/'last91-frozen-v1/questions.actual.candidate.jsonl'
assert sha(first.read_bytes())=='af86a0691763e6ee542d6474a808277e11fdbf2431313f988b478a76c48c68f8'
assert sha(last.read_bytes())=='541e12ec2b9922b48af5b2a1a9b80783ba55f94a8b2d6eea57e1ad1a171089e3'
proof=BASE/'first92-root-new-query-review-v1/reviews.actual92.new-query.jsonl'
assert sha(proof.read_bytes())=='f8499debe16f622c8b505adc4654b5f016d9ef7091622f3c64b91b8d92733c06'
approvals={r['parent_document_id']:(n,r) for n,r in enumerate(rows(proof),1)}
index=[]
for p in (first,last):
 for line,r in enumerate(rows(p),1):
  a=approvals.get(r['parent_document_id'])
  ref=None
  if a:
   n,v=a
   assert v['decision']=='accept' and v['new_question_semantic_review_pass'] is True
   assert v['question_sha256']==r['question_sha256'] and v['body_raw_sha256']==r['body_raw_sha256']
   assert v['source_query_row_canonical_sha256']==sha(canon(r))
   ref=dict(path=str(proof),sha256=sha(proof.read_bytes()),line=n,canonical_row_sha256=sha(canon(v)))
  index.append(dict(parent_document_id=r['parent_document_id'],position_in_current183=r['position_in_current183'],
                    grade=r['grade'],genre=r['genre'],artifact_scope=r['artifact_scope'],body_raw_sha256=r['body_raw_sha256'],
                    question_sha256=r['question_sha256'],question=r['question'],candidate_file=str(p),candidate_file_sha256=sha(p.read_bytes()),
                    candidate_line=line,candidate_row_canonical_sha256=sha(canon(r)),
                    query_independent_approval=ref,new_question_approved=a is not None,
                    current_body_approval=r['current_raw_body_prior_approval'],body_changed=False,new_parent_count=0,
                    final_adapter_and_codec_and_split_exposure_pending=True,training_ready=False,deployment=False))
assert len(index)==len({r['parent_document_id'] for r in index})==183
assert [r['position_in_current183'] for r in index]==list(range(1,184))
assert len({r['question_sha256'] for r in index})==183
out=BASE/'authored183-coverage-snapshot-v1';out.mkdir()
with (out/'parents.actual183.question-version-index.jsonl').open('x',encoding='utf-8',newline='\n') as f:
 for r in index:f.write(canon(r)+'\n')
summary=dict(positions=[1,183],current_raw_bodies_read=183,one_new_question_per_existing_parent=183,
             existing_parent_increment=0,new_body_edits=0,question_unique_count=183,
             nonauthor_new_question_approved_at_snapshot=92,new_question_pending_review_at_snapshot=91,
             first92_sha256=sha(first.read_bytes()),last91_sha256=sha(last.read_bytes()),
             index_sha256=sha((out/'parents.actual183.question-version-index.jsonl').read_bytes()),
             final_adapter_codec_split_exposure_pass=False,training_ready=False,deployment=False,
             finished_at=datetime.now().astimezone().isoformat())
with (out/'summary.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(summary,ensure_ascii=False))
