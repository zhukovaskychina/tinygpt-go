"""Self reread local grammar/quotation followup; independent approval remains false."""
import difflib,json,sys
from pathlib import Path
OUT=Path(__file__).resolve().parent;sys.path.insert(0,str(OUT.parent/'legacy-lines011-110-local-editor-v1'))
from freeze_remaining import sha,canon,objsha
rows={}
for p in OUT.glob('lines*.candidates.local-only.jsonl'):
 for r in map(json.loads,p.read_text(encoding='utf-8').splitlines()):rows[r['upload_source_line_one_based']]=(p,r)
R={
134:[('孝敬老人，如果成为传统，让','孝敬老人如果成为传统，就会让'),('不来照顾老人，人们行动吧。','不来照顾老人。人们，行动吧！')],
145:[('但现在，我却饱了！”许多人','但现在，我却饱了！许多人')],
152:[('只需要短短一滴水','只需要一滴水')],
153:[('穿得好”说完','穿得好。”说完'),('可以帮助许多的人”小猫','可以帮助许多的人。”小猫')],
156:[('因为他们家刚才来了的医生','因为他们家刚才来了医生')],
157:[('这会不会一种自然现象呢。','这会不会是一种自然现象呢？'),('这里面会不会有人呢，','这里面会不会有人呢？'),('这个铁球难道不是用铁做的吗。','这个铁球难道不是用铁做的吗？'),('记者讲到：','记者讲道：')],
184:[('要是像不能自理的那些人走一圈自己住的那个小区或者屯子都都不一定能找到家','要是像那些不能自理的人，走一圈自己住的那个小区或者屯子，都不一定能找到家')],
200:[('玩的时候腿一不小心跌倒了','玩的时候一不小心跌倒了')],
}
# line145 belongs to this directory's second batch; never touches prior partitions.
def ops(a,b):
 w=a;shift=0;result=[]
 for t,i,k,j,l in difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes():
  if t=='equal':continue
  old=a[i:k];new=b[j:l];pos=i+shift;assert w[pos:pos+len(old)]==old;before=sha(w);w=w[:pos]+new+w[pos+len(old):]
  result.append({'kind':t,'original_start':i,'original_end':k,'candidate_start':j,'candidate_end':l,'apply_current_offset':pos,'before':old,'after':new,'before_body_sha256':before,'after_body_sha256':sha(w),'reason':'localized grammar/punctuation or editor-introduced repeated token; no event/ending/number change'})
  shift+=len(new)-len(old)
 assert w==b;return result
out=[]
for n,replacements in R.items():
 p,source=rows[n];r=dict(source);prior=r['body_raw'];current=prior;explicit=[]
 for old,new in replacements:
  assert old in current,(n,old);count=current.count(old);before=sha(current);current=current.replace(old,new)
  explicit.append({'before':old,'after':new,'count':count,'before_body_sha256':before,'after_body_sha256':sha(current),'reason':'self reread bounded grammar/quote edit; original meaning retained'})
 r.update({'prior_candidate_file':p.name,'prior_candidate_file_sha256':sha(p.read_bytes()),'prior_candidate_row_sha256':objsha(source),'prior_candidate_body':prior,'prior_candidate_body_sha256':sha(prior),'prior_editor_operations':source['operations'],'body_raw':current,'body_raw_sha256':sha(current),'candidate_characters':len(current),'operations':ops(r['original_body'],current),'operations_from_prior':ops(prior,current),'explicit_followup_operations':explicit,'full_unified_diff':''.join(difflib.unified_diff(r['original_body'].splitlines(keepends=True),current.splitlines(keepends=True),fromfile='original',tofile='editor-v2')),'full_unified_diff_from_prior':''.join(difflib.unified_diff(prior.splitlines(keepends=True),current.splitlines(keepends=True),fromfile='editor-v1',tofile='editor-v2')),'editor_is_not_independent_approver':True,'editor_fulltext_reread_not_independent_approval':True,'independent_review_pass':False,'training_ready':False,'deployment':False,'new_parent_count':0})
 out.append(r)
p=OUT/'followup8-v2.candidates.local-only.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
 for r in out:f.write(canon(r)+'\n')
print(json.dumps({'file':p.name,'rows':len(out),'lines':list(R),'sha256':sha(p.read_bytes())}))
