from pathlib import Path
import json,hashlib,collections
s=Path("out/balanced-course-training-20261203/merge_v11_second100_reviewed91.py").read_text(encoding="utf-8").split("\nfor rel,sha in ")[0]
s=s.replace("body-batch-v11","body-batch-v13").replace("701-800-paired","1101-1200-paired").replace("03242a08881e34c69aea000410bd3494eefc9d3f5be3175084c87288336e7b07","571e15207531ddb4d6999dff5f6181fe8b3c0b7ba9de25ec1e2f605919a7bcbb")
exec(compile(s,__file__,"exec"))
def checked(rel,sha):
 p=B/rel;assert F(p)==sha;return p,read(p)
for rel,sha in [("1101-1150-root-joint-independent-v1/reviews.actual50.joint.jsonl","4fc973520dbc8c71569354ec34902b720c6a189002792265291e618396bcbdbf"),("1151-1200-legacy-joint-independent-v1/reviews.actual50.joint.jsonl","d13657e4deb9c26918b5bd2926ff7c05cd72ff5b96c0ea9929753f889840541d")]:
 p,rows=checked(rel,sha)
 for i,r in enumerate(rows,1):
  if r["decision"]!="accept":continue
  x=A[r["sequence"]];assert r["full_original_input"]==x;add(x["sequence"],x["body_raw"],x["question"],p,i,"teacher original independently reviewed",P,x["sequence"]-1100)
p,rows=checked("1101-1150-root-editor25-independent-v1/reviews.actual25.joint.jsonl","adc956b0f84870f3fd80fd578c588346e3f46646a4820a0d5d71dd533dd37cb7")
for i,r in enumerate(rows,1):
 assert r["decision"]=="accept" and r["body_review_pass"] and r["independent_editorial_review_pass"] and r["question_body_matching_supported"]
 x=r["full_candidate"];e=Path(r["source_candidate_file"]);j=r["source_candidate_line"];assert F(e)==r["source_candidate_file_sha256"] and read(e)[j-1]==x and H(x["body_raw"])==r["raw_body_sha256"];add(x["sequence"],x["body_raw"],x["question"],p,i,"root editorial independently approved by comprehensive",e,j)
p,rows=checked("1151-1200-legacy19-root-independent-v1/reviews.actual19.joint.jsonl","b70b89f4d8e8a703246d957c2b48875e6cc7f98ec50c83b3b0d3334813ea067c")
for i,r in enumerate(rows,1):
 if r["sequence"]==1195:continue
 assert r["decision"]=="accept" and r["body_semantic_review_pass"] and r["question_review_pass"]
 x=r["full_legacy_candidate"];e=Path(r["source_file"]);j=r["source_line"];assert F(e)==r["source_sha256"] and read(e)[j-1]==x and H(x["body_after_raw"])==r["body_raw_sha256"];add(x["sequence"],x["body_after_raw"],x["question"],p,i,"legacy editorial independently approved by root",e,j)
p,rows=checked("1195-author-followup-root-new-operation-review-v1/review.actual1.json","2bf2135a8281e249421853e9b4e2c18c52afd440cad17ae9f42381a27f808ee8")
r=rows[0];assert r["decision"]=="accept_new_wording" and r["new_operation_review_pass"] and r["unchanged_base_inherits_exact_prior_fulltext"];x=r["full_candidate"];e=Path(r["candidate_file"]);assert F(e)==r["candidate_sha256"] and read(e)[0]==x and H(x["body_after_raw"])==r["body_raw_sha256"];add(1195,x["body_after_raw"],x["question"],p,1,"author wording followup independently approved; exact unchanged base inherits prior non-author full approval",e,1)
err=B/"1101-1150-root-editor25-independent-v1/review-reason-erratum.actual1.json";assert F(err)=="bbe9b45c1377507a275a9375c454a243f5cfdb641522160299b1d832ba8e111f";sources[str(err)]=F(err);out[1103]["independent_review_reason_erratum"]=dict(file=str(err),sha256=F(err),metadata_only=True,body_unchanged=True)
holds={1153,1188,1194,1197,1198};assert len(out)==95 and set(A)-set(out)==holds;assert len({x["parent_document_id"] for x in out.values()})==95;assert sum(x["body_raw_sha256"]==x["original_teacher_body_sha256"] for x in out.values())==51;assert all(x["question"]==A[k]["question"] for k,x in out.items())
names=json.loads(Path("out/course-expansion-20261203/composition-inputs.json").read_text(encoding="utf-8"))["forbidden_entities"];assert not any(n in m["content"] for x in out.values() for m in x["messages"] for n in names)
D=B/"1101-1200-content-and-query-reviewed95-v1";D.mkdir();p=D/"pairs.actual95.content-and-query-reviewed.jsonl";p.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for _,x in sorted(out.items())),encoding="utf-8");m=dict(rows=95,parents=95,original_teacher_bodies=51,edited_bodies=44,question_changes=0,quarantined_sequences=sorted(holds),grade_counts=dict(collections.Counter(x["grade"] for x in out.values())),raw_body_characters=sum(len(x["body_raw"]) for x in out.values()),six_task_markers=0,held640_occurrences=0,source_sha256=sources,files={p.name:F(p)},global_independent_plot_and_split_pass=False,student_encoding_and_stop_pass=False,exposure_frozen=False,training_ready=False,deployment=False);(D/"manifest.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps({k:v for k,v in m.items() if k!="source_sha256"},ensure_ascii=False))
