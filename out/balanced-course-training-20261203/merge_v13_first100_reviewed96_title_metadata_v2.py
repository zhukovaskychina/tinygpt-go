from pathlib import Path
import json,hashlib,collections
s=Path("out/balanced-course-training-20261203/merge_v11_second100_reviewed91.py").read_text(encoding="utf-8").split("\nfor rel,sha in ")[0]
s=s.replace("body-batch-v11","body-batch-v13").replace("701-800-paired","1001-1100-paired").replace("03242a08881e34c69aea000410bd3494eefc9d3f5be3175084c87288336e7b07","ec2d526b7b56c123bc681ab7dfd69cfbb85e713accc2200198991b71bb524b26").replace("k not in out and q==x['question']","k not in out and q")
exec(compile(s,__file__,"exec"))
def checked(rel,sha):
 p=B/rel;assert F(p)==sha,(str(p),F(p));return p,read(p)
def ref(r):
 p=Path(r["file"]);assert F(p)==r["sha256"];x=read(p)[r["line"]-1];assert H(C(x))==r["row_canonical_sha256"];sources[str(p)]=F(p);return p,x
for rel,sha in [("1001-1050-root-joint-independent-v1/reviews.actual50.joint.jsonl","03cb55e4f08f16cecb7d1693d18ee446eed42c3f741c7b442c81048f757586ca"),("1051-1100-legacy-joint-independent-v1/reviews.actual50.joint.jsonl","39984ffab9ce6f3a3cad912e3a7f1ae284fd5684d4d9aa02b2da67dff7411f2d")]:
 p,rows=checked(rel,sha)
 for i,r in enumerate(rows,1):
  if r["decision"]!="accept":continue
  x=A[r["sequence"]];assert r["full_original_input"]==x;add(x["sequence"],x["body_raw"],x["question"],p,i,"teacher original independently reviewed",P,x["sequence"]-1000)
p,rows=checked("1001-1050-root25-legacy-independent-v1/reviews.actual25.nonauthor-joint.jsonl","196bad618548e81f7480dcf46b3ac1c8a4b901815d2ae50ee8bd8e11e52ba537")
for i,r in enumerate(rows,1):
 if r["decision"]!="accept":continue
 x=r["full_current_candidate"];e=Path(r["candidate_file"]);assert F(e)==r["candidate_file_sha256"] and read(e)[r["candidate_line"]-1]==x;assert r["current_body_content_review_pass"] and r["query_review_pass"] and H(x["body_raw"])==r["current_body_sha256"]
 add(x["sequence"],x["body_raw"],x["question"],p,i,"root editorial independently approved by legacy",e,r["candidate_line"])
p,rows=checked("1051-1100-legacy22-root-independent-v1/reviews.actual22.joint.jsonl","68ade1b6bb7b32c4e4a8fc4dfc46ba3d9ed30c306749918f95f99c610d7df9f2")
for i,r in enumerate(rows,1):
 if r["decision"]!="accept":continue
 x=r["full_legacy_candidate"];e=Path(r["source_file"]);assert F(e)==r["source_sha256"] and read(e)[r["source_line"]-1]==x;assert r["body_semantic_review_pass"] and r["question_review_pass"] and H(x["body_after_raw"])==r["body_raw_sha256"]
 add(x["sequence"],x["body_after_raw"],x["question"],p,i,"legacy editorial independently approved by root",e,r["source_line"])
p,rows=checked("root-followups6-legacy-new-operations-independent-v1/reviews.actual6.new-operations.jsonl","79378d5822d1c64b7242f56fced9d9b30f40c569445b4147ae47a0aba20c9fc7")
for i,r in enumerate(rows,1):
 assert r["new_operations_pass"] and r["question_unchanged"] and r["decision"].startswith("accept")
 e,x=ref(r["candidate_reference"]);bp,base=ref(r["prior_independent_full_read_reference"]);assert x["sequence"]==r["sequence"] and H(x["body_raw"])==r["current_body_sha256"]
 add(x["sequence"],x["body_raw"],x["question"],p,i,"root new operations independently approved; exact base non-author full approval inherited",e,r["candidate_reference"]["line"])
holds={1004,1030,1084,1099};assert len(out)==96 and set(A)-set(out)==holds;assert len({x["parent_document_id"] for x in out.values()})==96
assert sum(x["body_raw_sha256"]==x["original_teacher_body_sha256"] for x in out.values())==50
assert {k for k,x in out.items() if x["question"]!=A[k]["question"]}=={1054}
out[1054]["source_card_title"]=out[1054]["title"];out[1054]["title"]="书桌上的装饰小葫芦";out[1054]["selected_title_override"]="书桌上的装饰小葫芦";out[1054]["source_card_all_details_pass"]=False
names=json.loads(Path("out/course-expansion-20261203/composition-inputs.json").read_text(encoding="utf-8"))["forbidden_entities"];assert not any(n in m["content"] for x in out.values() for m in x["messages"] for n in names)
D=B/"1001-1100-content-and-query-reviewed96-v2";D.mkdir();p=D/"pairs.actual96.content-and-query-reviewed.jsonl";p.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for _,x in sorted(out.items())),encoding="utf-8")
m=dict(rows=96,parents=96,original_teacher_bodies=50,edited_bodies=46,question_changes=1,quarantined_sequences=sorted(holds),grade_counts=dict(collections.Counter(x["grade"] for x in out.values())),raw_body_characters=sum(len(x["body_raw"]) for x in out.values()),six_task_markers=0,held640_occurrences=0,source_sha256=sources,files={p.name:F(p)},global_independent_plot_and_split_pass=False,student_encoding_and_stop_pass=False,exposure_frozen=False,training_ready=False,deployment=False)
(D/"manifest.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps({k:v for k,v in m.items() if k!="source_sha256"},ensure_ascii=False))
