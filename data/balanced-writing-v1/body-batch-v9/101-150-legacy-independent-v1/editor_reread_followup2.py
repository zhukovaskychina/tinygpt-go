import difflib,hashlib,json
from pathlib import Path
OUT=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
p=OUT/'local-edits.candidate.jsonl'
assert sha(p.read_bytes())=='5650f176eb6e1a8879fb417f02dfbead7a7626124bcd42128fa6b17e913316ff'
rows=list(map(json.loads,p.read_text(encoding='utf-8').splitlines()))
ops={117:('圆门里的衣服转慢了，像只眨眼的眼睛','圆门像只眨眼的眼睛，里面的衣服渐渐转慢了','编辑者全文复读发现前版换主语后比喻受事跟着变成衣服；保门形比喻，明确里面衣物转动。'),135:('但现在，它们还只是','现在，它们还只是','编辑者全文复读：删未来盖门句后，不必保原转折词；只局部顺句。')}
result=[]
for e in rows:
 if e['sequence'] not in ops:continue
 old,new,reason=ops[e['sequence']];prior=e['body_raw'];assert prior.count(old)==1
 body=prior.replace(old,new)
 n=dict(e)
 n.update({'prior_candidate_file_sha256':sha(p.read_bytes()),'prior_candidate_row_sha256':sha(canon(e).encode()),'prior_candidate_body_sha256':e['body_raw_sha256'],'body_raw':body,'body_raw_sha256':sha(body.encode()),'operations_from_prior':[{'before':old,'after':new,'count':1,'reason':reason,'before_body_sha256':sha(prior.encode()),'after_body_sha256':sha(body.encode())}],'full_unified_diff_from_prior':''.join(difflib.unified_diff(prior.splitlines(keepends=True),body.splitlines(keepends=True),fromfile='local-v1',tofile='local-v2')),'full_unified_diff':''.join(difflib.unified_diff(e['original_body'].splitlines(keepends=True),body.splitlines(keepends=True),fromfile='original',tofile='local-editorial-v2')),'editor_reread_only_not_independent_approval':True,'independent_review_pass':False,'training_ready':False})
 result.append(n)
target=OUT/'local-edits.followup2-v2.candidate.jsonl'
with target.open('x',encoding='utf-8',newline='\n') as f:
 for n in result:f.write(canon(n)+'\n')
print('followup2_sha256',sha(target.read_bytes()))
for r in result:print('FULL LATEST',r['sequence'],r['body_raw'])
