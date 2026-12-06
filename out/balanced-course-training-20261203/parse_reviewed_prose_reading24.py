import json,hashlib,collections
from pathlib import Path
B=Path("data/reading-reviewed-prose-v1/pilot24-frozen-v1");I=[json.loads(l) for l in (B/"source-index.actual24.jsonl").read_text(encoding="utf-8").splitlines()];M={x["job_id"]:x for x in I};T=[json.loads(l) for l in (B/"teacher-completed-review-input-v1/all24.full-review.input.jsonl").read_text(encoding="utf-8").splitlines()];R=[];E=[];C=collections.Counter()
for t in T:
 x=M[t["job"]["id"]];body=x["source_body"]
 try:
  ans=json.loads(t["body_raw"]);assert isinstance(ans,list) and len(ans)==2
  for i,z in enumerate(ans):assert set(z)=={"question","answer","kind","evidence","reason"} and z["kind"]==x["target_kinds"][i] and all(isinstance(z[k],str) and z[k] for k in ["question","answer","kind","reason"]) and isinstance(z["evidence"],list) and all(isinstance(v,str) and v for v in z["evidence"])
 except (ValueError,AssertionError,TypeError,KeyError) as ex:
  E.append(dict(job_id=t["job"]["id"],source_index=x,full_teacher_result=t,protocol_error=str(ex),decision="hold_invalid_teacher_JSON_or_schema",training_ready=False));continue
 for i,z in enumerate(ans):
  literal=all(v in body for v in z["evidence"]);unknown=z["kind"]=="insufficient";C[z["kind"]]+=1;C["evidence_nonliteral"]+=not literal;rid=x["job_id"]+"-q"+str(i+1)
  row=dict(id=rid,capability="reading",category=z["kind"],subject="reading",parent_document_id=x["source_parent_document_id"],source_body_sha256=x["source_body_sha256"],grade=x["full_reviewed_source"]["grade"],messages=[dict(role="user",content="请阅读短文并回答问题。短文："+body+"问题："+z["question"]),dict(role="assistant",content=z["answer"])],teacher_proposed_QA=z,source_index=x,full_teacher_generation_result=t,evidence_literal=literal,information_insufficient=unknown,body_content_approval_inherited=True,QA_semantic_review_pass=False,training_ready=False,deployment=False)
  assert not any(tag in m["content"] for m in row["messages"] for tag in ["【对话】","【作文】","【解题】","【推理】","【工具】","【推导】","\r","\n","\ufffd"]);R.append(row)
D=B/"qa-candidates-and-protocol-holds-v1";D.mkdir();R.sort(key=lambda x:x["id"]);files={}
for name,rows in [("reading.actual"+str(len(R))+".candidate.jsonl",R),("protocol-holds.actual"+str(len(E))+".jsonl",E)]:
 p=D/name;p.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in rows),encoding="utf-8");files[name]=hashlib.sha256(p.read_bytes()).hexdigest()
m=dict(rows=len(R),source_parents=len({x["parent_document_id"] for x in R}),held_jobs=len(E),counts=dict(C),files=files,source_prose_reuse_not_new_original_content=True,source_group_split_required=True,teacher_generated_QA_not_independently_approved=True,training_ready=False,deployment=False);(D/"manifest.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps(m,ensure_ascii=False))
for x in I[:6]:
 qa=[{k:y["teacher_proposed_QA"][k] for k in ["kind","question","answer","evidence","reason"]} for y in R if y["parent_document_id"]==x["source_parent_document_id"]];print(json.dumps(dict(sequence=x["sequence"],grade=x["full_reviewed_source"]["grade"],parent=x["source_parent_document_id"],body=x["source_body"],QA=qa),ensure_ascii=False))
