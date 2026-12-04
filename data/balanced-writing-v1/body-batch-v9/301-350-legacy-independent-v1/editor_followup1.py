import difflib,hashlib,json
from pathlib import Path
OUT=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
p=OUT/'local-edits.actual16.candidate.jsonl'
assert sha(p.read_bytes())=='3087d2219ab630989905d15d8a334d3589271a4a3f10cce41280eb846982cf26'
e=next(r for r in map(json.loads,p.read_text(encoding='utf-8').splitlines()) if r['sequence']==305)
old='老师收齐确认后，我们才会按明确同意的范围安排录音。'
new='老师收到确认后，我们才会按明确同意的范围安排录音。'
assert e['body_raw'].count(old)==1
prior=e['body_raw'];body=prior.replace(old,new);n=dict(e)
n.update({'prior_candidate_file_sha256':sha(p.read_bytes()),'prior_candidate_row_sha256':sha(canon(e).encode()),'prior_candidate_body_sha256':e['body_raw_sha256'],'body_raw':body,'body_raw_sha256':sha(body.encode()),'operations_from_prior':[{'before':old,'after':new,'count':1,'reason':'编辑者全文复读：源只要求老师收到确认后录明确同意者，不新增必须全员反馈齐的条件。','before_body_sha256':sha(prior.encode()),'after_body_sha256':sha(body.encode())}],'full_unified_diff_from_prior':''.join(difflib.unified_diff(prior.splitlines(keepends=True),body.splitlines(keepends=True),fromfile='local-v1',tofile='local-v2')),'full_unified_diff':''.join(difflib.unified_diff(e['original_body'].splitlines(keepends=True),body.splitlines(keepends=True),fromfile='original',tofile='local-editorial-v2')),'editor_reread_only_not_independent_approval':True,'independent_review_pass':False,'training_ready':False})
target=OUT/'local-edits.followup1-v2.candidate.jsonl'
with target.open('x',encoding='utf-8',newline='\n') as f:f.write(canon(n)+'\n')
print('followup1_sha256',sha(target.read_bytes()));print('LATEST FULL 305',body)
