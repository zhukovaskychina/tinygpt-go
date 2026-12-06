"""Bounded self-reread corrections; not independent approval. Do not overwrite."""
import difflib,json
from pathlib import Path
from freeze_remaining import OUT,sha,canon,objsha
sources=['lines031-050','lines051-070','lines071-090','lines091-110']
rows={r['upload_source_line_one_based']:(OUT/(n+'.candidates.local-only.jsonl'),r) for n in sources for r in map(json.loads,(OUT/(n+'.candidates.local-only.jsonl')).read_text(encoding='utf-8').splitlines())}
changes={
100:[('你们一定要打好坐','你们一定要好好打坐','只理顺动宾语序，不引入新的宗教规制')],
101:[('它','他','孙悟空原文为他；人物拟人代词保原，不需动物化该角色')],
104:[('什么不尊老爱幼的事都能让它生气','什么不尊老爱幼的事都能让他生气','芝麻为人类孩子，编辑时它是新引入的代词错，恢复他，不改变角色')],
110:[('在墙上画了自己','在墙上画了小猴子','墙上是小猴子画像、妈妈因想念小猴子画画；明确宾语，避免最近主语妈妈的自己歧义')],
}
def ops(a,b):
 out=[];w=a;shift=0
 for t,i,k,j,l in difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes():
  if t=='equal':continue
  old=a[i:k];new=b[j:l];pos=i+shift;assert w[pos:pos+len(old)]==old
  before=sha(w);w=w[:pos]+new+w[pos+len(old):]
  out.append({'kind':t,'original_start':i,'original_end':k,'candidate_start':j,'candidate_end':l,'apply_current_offset':pos,'before':old,'after':new,'before_body_sha256':before,'after_body_sha256':sha(w),'reason':'faithful typo/referent/grammar followup, per-parent explicit reason retained'})
  shift+=len(new)-len(old)
 assert w==b
 return out
out=[]
for line,rr in changes.items():
 p,r=rows[line];prior=r['body_raw'];w=prior;explicit=[]
 for old,new,reason in rr:
  assert old in w,(line,old)
  count=w.count(old);before=sha(w);w=w.replace(old,new)
  explicit.append({'before':old,'after':new,'count':count,'before_body_sha256':before,'after_body_sha256':sha(w),'reason':reason})
 r=dict(r);r.update({'prior_candidate_file':str(p.name),'prior_candidate_file_sha256':sha(p.read_bytes()),'prior_candidate_row_sha256':objsha(rows[line][1]),'prior_candidate_body_sha256':sha(prior),'prior_candidate_body':prior,'prior_editor_operations':r['operations'],'body_raw':w,'body_raw_sha256':sha(w),'candidate_characters':len(w),'operations':ops(r['original_body'],w),'operations_from_prior':ops(prior,w),'explicit_followup_operations':explicit,'full_unified_diff':''.join(difflib.unified_diff(r['original_body'].splitlines(keepends=True),w.splitlines(keepends=True),fromfile='original',tofile='editor-v2')),'full_unified_diff_from_prior':''.join(difflib.unified_diff(prior.splitlines(keepends=True),w.splitlines(keepends=True),fromfile='editor-v1',tofile='editor-v2')),'editor_followup_not_new_parent':True,'editor_fulltext_reread_not_independent_approval':True,'independent_review_pass':False,'training_ready':False,'deployment':False})
 out.append(r)
p=OUT/'remaining80.followup4-v2.candidates.local-only.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
 for r in out:f.write(canon(r)+'\n')
print(json.dumps({'file':p.name,'rows':len(out),'lines':list(changes),'sha256':sha(p.read_bytes())}))
