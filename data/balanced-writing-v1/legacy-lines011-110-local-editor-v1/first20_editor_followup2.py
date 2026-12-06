import difflib,hashlib,json
from pathlib import Path
OUT=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
p=OUT/'first20.candidates.local-only.jsonl'
assert sha(p.read_bytes())=='5a2fdb873898497b2ce0665433233c9ec855a620f36ce974c56eb919d96f8b9c'
replacements={21:[('小老鼠看见它后面有一条柳树的树枝','小老鼠看见自己后面有一条柳树的树枝','原他后面指小老鼠自身，统一它后易与树枝歧义，用自己明确原指代'),('小老鼠还没抓住，掉到了地上','小老鼠还没抓牢，掉到了地上','原没把住是没有抓牢，保前面已抓枝而失握，不改成从没抓到')],28:[('它们明天再也没有出去','第二天，它们没有出去','原明天是相对老虎计划的次日，叙述结果用第二天；后永久不外出原结局和重复全保留')]}
rows=[]
for e in map(json.loads,p.read_text(encoding='utf-8').splitlines()):
 line=e['upload_source_line_one_based']
 if line not in replacements:continue
 prior=e['body_raw'];cur=prior;ops=[]
 for old,new,reason in replacements[line]:
  assert cur.count(old)==1;before=cur;cur=cur.replace(old,new)
  ops.append({'before':old,'after':new,'count':1,'reason':reason,'before_body_sha256':sha(before.encode()),'after_body_sha256':sha(cur.encode())})
 n=dict(e);n.update({'prior_candidate_file_sha256':sha(p.read_bytes()),'prior_candidate_row_sha256':sha(canon(e).encode()),'prior_candidate_body_sha256':e['body_raw_sha256'],'body_raw':cur,'body_raw_sha256':sha(cur.encode()),'candidate_characters':len(cur),'operations_from_prior':ops,'full_unified_diff_from_prior':''.join(difflib.unified_diff(prior.splitlines(keepends=True),cur.splitlines(keepends=True),fromfile='proofreading-v1',tofile='proofreading-v2')),'full_unified_diff':''.join(difflib.unified_diff(e['original_body'].splitlines(keepends=True),cur.splitlines(keepends=True),fromfile='original-upload-body',tofile='faithful-local-candidate-v2')),'editor_fulltext_reread_not_independent_approval':True,'independent_review_pass':False})
 rows.append(n)
target=OUT/'first20.followup2-v2.candidates.local-only.jsonl'
with target.open('x',encoding='utf-8',newline='\n') as f:
 for r in rows:f.write(canon(r)+'\n')
print('followup2_sha256',sha(target.read_bytes()))
for r in rows:print('LATEST FULL SOURCE LINE',r['upload_source_line_one_based'],r['body_raw'])
