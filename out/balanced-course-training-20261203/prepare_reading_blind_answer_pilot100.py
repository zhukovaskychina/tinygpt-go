from pathlib import Path
import json,hashlib,random,collections,datetime
P=Path("data/legacy-reviewed-course-v1/base-review-v2/review-candidates.jsonl");F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();H=lambda s:hashlib.sha256(s.encode()).hexdigest();C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"));assert F(P)=="049e9bb2f03f6304c19ebcaecaa71b7a95a6fba3dc23b26e620acf60ea96c6fc"
A=[(i,json.loads(l)) for i,l in enumerate(P.read_text(encoding="utf-8").splitlines(),1)];a=[(i,x) for i,x in A if x.get("capability")=="reading"];assert len(a)==3000
names=json.loads(Path("out/course-expansion-20261203/composition-inputs.json").read_text(encoding="utf-8"))["forbidden_entities"]
buckets=collections.defaultdict(list)
for line,x in a:
 q,answer=[m["content"] for m in x["messages"]];context=q.split("短文：",1)[1].rsplit("问题：",1)[0];assert answer in context
 if len(q)+len(answer)+120>2048:continue
 assert not any(t in q+answer for t in ("【对话】","【作文】","【解题】","【推理】","【工具】","【推导】")) and not any(n in q+answer for n in names)
 bucket="short_le300" if len(context)<=300 else "medium301_600" if len(context)<=600 else "long601_1000"
 buckets[bucket].append((line,x))
rng=random.Random(20261204100);selected=[];seen=set()
# Explicit length strata, one question per source context for this bounded pilot.
for bucket,n in [("short_le300",20),("medium301_600",40),("long601_1000",40)]:
 vals=list(buckets[bucket]);rng.shuffle(vals);part=[]
 for line,x in vals:
  key=x["source_context_sha256"]
  if key in seen:continue
  seen.add(key);part.append((line,x,bucket))
  if len(part)==n:break
 assert len(part)==n,(bucket,len(part));selected.extend(part)
D=Path("data/legacy-reviewed-course-v1/reading-answer-independent-pilot100-v1");D.mkdir();jobs=[];index=[]
system='你是小学阅读题的离线审核员。实际阅读完整短文和问题，只按短文证据作答，不凭外部常识改写材料，不知道则如实标明。没有提供原参考答案。判断这道题及材料是否适合小学生阅读训练：普通解释性词语可以保留，密集大学术语或临床专业段落应标advanced，材料缺失或问题歧义标unclear。只输出一个JSON对象，字段为difficulty（elementary/advanced/unclear）、answer（尽量从原文选取最小充分连续片段，无法确定时为空串）、evidence（原文中直接支持答案的一句连续原文，不用省略号替代）、reason（简短说明适读性和问题是否能由该证据回答）。不要输出代码围栏或额外段落。'
for seq,(line,x,bucket) in enumerate(selected,1):
 q=x["messages"][0]["content"];jid=f"reading-independent-pilot-{seq:04d}"
 job=dict(id=jid,task="reading_grounded_answer_review",system=system,prompt=q,temperature=0,max_new_tokens=650,metadata=dict(source_id=x["id"],source_context_sha256=x["source_context_sha256"],source_question_sha256=H(q),length_stratum=bucket,source_answer_in_model_prompt=False,reading_course_scope="source-grounded extractive comprehension",training_ready=False,deployment=False))
 jobs.append(job);index.append(dict(sequence=seq,job_id=jid,source_file=str(P),source_file_sha256=F(P),source_line=line,source_row_sha256=H(C(x)),full_original_row=x,length_stratum=bucket,job_sha256=H(C(job)),reference_answer_not_teacher_input=True,source_answer_correctness_not_assumed=True,already_opened_status="not called global blind; bounded new pilot, historical overlap not certified",independent_review_pass=False,training_ready=False,deployment=False))
files={}
for name,rows in [("jobs.reading100.jsonl",jobs),("source-index.actual100.local-only.jsonl",index)]:
 p=D/name;p.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in rows),encoding="utf-8");files[name]=F(p)
m=dict(finished_at=datetime.datetime.now().astimezone().isoformat(),source_sha256=F(P),source_reading_rows=3000,eligible_length_candidates=sum(map(len,buckets.values())),eligible_counts={k:len(v) for k,v in buckets.items()},actual_jobs=100,unique_source_contexts=len(seen),sampling_seed=20261204100,strata={"short_le300":20,"medium301_600":40,"long601_1000":40},reference_answer_visible_in_system_prompt=False,metadata_not_tokenized=True,final_student_codec_not_yet_run=True,teacher_generation_not_content_acceptance=True,training_ready=False,deployment=False,files=files);(D/"manifest.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps(m,ensure_ascii=False))
