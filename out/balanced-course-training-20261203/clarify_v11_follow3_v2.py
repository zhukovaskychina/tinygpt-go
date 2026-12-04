import pathlib,json,hashlib,difflib
B=pathlib.Path('data/balanced-writing-v1/body-batch-v11');P=B/'751-800-root-followup3-v1/pairs.actual3.candidate.jsonl';H=lambda s:hashlib.sha256(s.encode()).hexdigest();assert hashlib.sha256(P.read_bytes()).hexdigest()=='92264ab96b9201d5a504176eb04767b160875e5aaf8281149503568fc3575330';rows=[json.loads(l) for l in P.read_text(encoding='utf-8').splitlines()]
for x in rows:
 x['prior_root_v1_candidate_file']=str(P);x['prior_root_v1_candidate_file_sha256']=hashlib.sha256(P.read_bytes()).hexdigest()
 if x['sequence']!=760:continue
 before=x['body_raw'];old='只有他立刻停下来';new='另一位同学立刻停下来';assert before.count(old)==1;after=before.replace(old,new,1);assert after.replace(new,old,1)==before;x['root_v1_body_raw']=before;x['root_v1_body_raw_sha256']=H(before);x['root_v1_to_v2_operations']=[dict(before=old,after=new)];x['body_raw']=after;x['body_raw_sha256']=H(after);flat=''.join(after.splitlines());x['derived_single_paragraph_body']=flat;x['derived_single_paragraph_sha256']=H(flat);x['operations_from_prior'].append(dict(before=old,after=new));s=x['prior_body_raw']
 for op in x['operations_from_prior']:assert s.count(op['before'])==1;s=s.replace(op['before'],op['after'],1)
 assert s==after;x['full_diff_from_prior']=''.join(difflib.unified_diff(x['prior_body_raw'].splitlines(True),after.splitlines(True),fromfile='comprehensive editor25',tofile='root followup3 v2'));x['reason']+=' 生活回忆里另一个同学施助，明确不让故事孩子或摔伤者自己成为施助者。'
D=B/'751-800-root-followup3-v2';D.mkdir();p=D/'pairs.actual3.candidate.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows),encoding='utf-8');print(hashlib.sha256(p.read_bytes()).hexdigest())
