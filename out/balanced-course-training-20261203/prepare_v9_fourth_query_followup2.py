import json,pathlib,hashlib
B=pathlib.Path('data/balanced-writing-v1/body-batch-v9');P=B/'fourth100-natural-query93-candidate-v1/pairs.actual93.candidate.jsonl';H=lambda s:hashlib.sha256(s.encode()).hexdigest();A=[json.loads(l) for l in P.read_text(encoding='utf-8').splitlines()];out=[]
changes={322:('边整理花边哼歌的姐姐','边整理包装纸边哼歌的姐姐'),400:('向明天借来一小时的钟','想向明天借一小时的钟')}
for x in A:
 if x['sequence'] not in changes:continue
 old,new=changes[x['sequence']];q=x['question'];assert q.count(old)==1;y=dict(x);y.update(prior_question=q,prior_question_sha256=x['question_sha256'],source_title_before_query_adaptation=x['title'],title=new,question=q.replace(old,new),query_author='root AI question-only followup after actual whole-body read; not independent approver',source_prior_candidate_file=str(P),source_prior_candidate_file_sha256=hashlib.sha256(P.read_bytes()).hexdigest());y['question_sha256']=H(y['question']);y['messages']=[dict(role='user',content=y['question']),dict(role='assistant',content=y['derived_single_paragraph_body'])];assert H(y['body_raw'])==x['body_raw_sha256'];out.append(y)
assert len(out)==2;D=B/'fourth100-natural-query-followup2-v1';D.mkdir();p=D/'pairs.actual2.candidate.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf-8');print(hashlib.sha256(p.read_bytes()).hexdigest())
