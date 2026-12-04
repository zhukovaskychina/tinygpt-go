from pathlib import Path
import json,hashlib,collections,random,datetime
F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();H=lambda s:hashlib.sha256(s.encode()).hexdigest();C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
S=[("data/balanced-writing-v1/body-batch-v12/901-1000-content-and-query-reviewed98-v1/pairs.actual98.content-and-query-reviewed.jsonl","16ba7ff4c095c4f43555434aaeb702cb98a4763143d54a4dd90f69c73ebf6db7"),("data/balanced-writing-v1/body-batch-v13/1001-1100-content-and-query-reviewed96-v2/pairs.actual96.content-and-query-reviewed.jsonl","3433f10c40eec6edff32f0366a1014f124c0599ecea72b812bad8386d962c047")]
buckets=collections.defaultdict(list)
for path,sha in S:
 p=Path(path);assert F(p)==sha
 for i,l in enumerate(p.read_text(encoding="utf-8").splitlines(),1):
  x=json.loads(l)
  if x["writing_subtype"] in ["reading_reflection","direct_document"]:continue
  assert x["body_content_review_pass"] and x["query_review_pass"]
  buckets[x["grade"]].append((p,sha,i,x))
rng=random.Random(2026120424);selected=[]
for g in range(1,7):
 vals=list(buckets[g]);rng.shuffle(vals);assert len(vals)>=4;selected.extend(vals[:4])
D=Path("data/reading-reviewed-prose-v1/pilot24-frozen-v1");D.mkdir(parents=True)
kinds=[("literal","sequence"),("cause","word_in_context"),("summary","insufficient")];jobs=[];index=[]
system='你是小学阅读题离线编写员。材料是已经审阅的虚构小学短文。只依据完整短文编两道题，分别使用指定两种题型。问题自然简明，不加题型标签，不要求课外知识。literal问明写的人物物品地点动作；sequence问有明确先后的动作；cause问文中能支持的原因；word_in_context问文中词语在本句的意思；summary概括实际主要内容，不强加道德口号；insufficient问文中未交代的一项具体信息，答案明确为“短文没有说明，无法确定。”，不能拿常识猜答案。不要为了出题把文中猜测写成事实。每题输出question、answer、kind、evidence、reason：evidence为支持答案的原文字串列表，逐字复制，不插空格或省略号；insufficient的evidence可为空列表，reason简述缺什么。只输出长度恰为2的JSON数组，不加围栏或额外文字。'
for seq,(p,sha,line,x) in enumerate(selected,1):
 body=x["messages"][1]["content"];pair=kinds[(seq-1)%3];jid=f"reviewed-prose-reading-{seq:03d}";prompt="阅读目标：小学"+str(x["grade"])+"年级。两题类型依次为"+"、".join(pair)+"。完整短文："+body
 job=dict(id=jid,task="source_grounded_reading_question_generation",system=system,prompt=prompt,temperature=0,max_new_tokens=1000,metadata=dict(parent_document_id=x["parent_document_id"],source_body_sha256=H(body),source_file=str(p),source_file_sha256=sha,source_line=line,source_grade=x["grade"],target_kinds=list(pair),new_writing_parent_count=0,source_prose_reuse_must_be_disclosed=True,same_source_parent_split_required=True,training_ready=False,deployment=False))
 jobs.append(job);index.append(dict(sequence=seq,job_id=jid,source_file=str(p),source_file_sha256=sha,source_line=line,source_row_sha256=H(C(x)),full_reviewed_source=x,source_parent_document_id=x["parent_document_id"],source_body=body,source_body_sha256=H(body),target_kinds=list(pair),job_sha256=H(C(job)),new_writing_parents=0,independent_content_review_pass=False,training_ready=False,deployment=False))
assert len({x["source_parent_document_id"] for x in index})==24
files={}
for name,rows in [("jobs.reading24.jsonl",jobs),("source-index.actual24.jsonl",index)]:
 p=D/name;p.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in rows),encoding="utf-8");files[name]=F(p)
m=dict(finished_at=datetime.datetime.now().astimezone().isoformat(),actual_source_parents=24,grade_counts={str(g):4 for g in range(1,7)},target_QA_count=48,target_kinds=dict(collections.Counter(k for x in index for k in x["target_kinds"])),source_semantic_approval_inherited_by_exact_sha=True,new_writing_parents=0,source_reuse_not_new_prose=True,final_group_split_pending=True,teacher_and_independent_QA_reviews_pending=True,files=files,training_ready=False,deployment=False);(D/"manifest.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps(m,ensure_ascii=False))
