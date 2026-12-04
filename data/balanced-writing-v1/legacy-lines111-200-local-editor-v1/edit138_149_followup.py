"""Two local source-supported edits after root feedback; never self-approve."""
import difflib,json,sys
from pathlib import Path
BASE=Path(__file__).resolve().parent;sys.path.insert(0,str(BASE.parent/'legacy-lines011-110-local-editor-v1'))
from freeze_remaining import ROOT,sha,objsha,canon,TAGS
PRIOR=BASE/'lines131-150.candidates.local-only.jsonl';assert sha(PRIOR.read_bytes())=='8a73e9ce06c1aa1c4f500c67dfd5f340f9d467414ce5f5222e2b69ba1b7c4dbc'
OUT=BASE/'editor138-149-followup2-v3';rows=list(map(json.loads,PRIOR.read_text(encoding='utf-8').splitlines()))
NEW149='''在一个晴朗的日子，森林里的动物们都在一起玩耍。忽然，只听见天空上响起了轰隆隆的声音，又听见“哇”的一声，动物们都被惊吓了，不知道发生了什么。这时，一只小兔子从天而降，别的动物也看见了，也很好奇。这只兔子摔到了地上，马上站了起来。小熊很奇怪，就说：“小白兔，你怎么会从天上掉下来呢？”小兔子说：“我也不知道，我就不自觉地掉了下来。”
这时，另一只小兔子也来了。它们看了看这两只小兔子，长得一模一样。小兔子乖乖看见了，说道：“怎么会有和我长得一模一样的我呢？这到底是怎么回事？”从天上掉下来的小兔子说道：“你该不会是冒充我的吧！”乖乖说道：“我才是真正的乖乖兔，你才不是呢！”大家都很想知道：谁到底是真正的乖乖兔？
这时，小熊想到了一个办法，说道：“我可以考考你们两个问题，看看谁不知道，谁就不是真正的乖乖兔了。”首先，小熊问：“我最喜欢吃什么？”她们整齐地说道：“蜂蜜。”接着，它们又问了很多问题，可是都没有判断出谁到底是乖乖兔。
到了午睡的时间，小动物们都躺在地上睡着了，睡得很香。只有乖乖兔从睡梦中醒来，一直在想为什么有跟自己长得一样的兔子。这时，她看见另一只小兔子脚下的标记和自己的标记一模一样，只是另一只兔子的标记在左边。乖乖兔回忆起小时候，自己有个姐姐，姐姐的标记就是在左边，原来和大家生活在同一个森林里。有一天，姐姐不知道跑到哪里了，就再也找不到她了。乖乖兔总算知道了，旁边的这只兔子就是自己的姐姐，乖乖兔很开心。
等伙伴们醒来，乖乖兔把这件事情告诉了大家，它们也很开心。姐姐也醒来了，妹妹一下子抱住了姐姐。乖乖兔把脚抬了起来，姐姐也想到了这个情景，也想起来了。它们开开心心地在森林里玩了起来，一起住在大森林里。'''
def ops(a,b):
 w=a;shift=0;out=[]
 for tag,i,k,j,l in difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes():
  if tag=='equal':continue
  old=a[i:k];new=b[j:l];pos=i+shift;assert w[pos:pos+len(old)]==old;before=sha(w);w=w[:pos]+new+w[pos+len(old):]
  out.append({'kind':tag,'original_start':i,'original_end':k,'candidate_start':j,'candidate_end':l,'apply_current_offset':pos,'before':old,'after':new,'before_body_sha256':before,'after_body_sha256':sha(w),'reason':'source-supported localized pronoun/grammar/recognition-state followup, not new story'})
  shift+=len(new)-len(old)
 assert w==b;return out
out=[]
for line,r0 in enumerate(rows,1):
 n=r0['upload_source_line_one_based']
 if n not in [138,149]:continue
 r=dict(r0);prior=r['body_raw']
 if n==138:
  old='小猴子一看是一个桃子，刚要把这个桃子踢得远远的。';new='小猴子刚要把这个桃子踢得远远的。';assert prior.count(old)==1;current=prior.replace(old,new)
  reason='删除与随后刚认桃/先以石矛盾的提前识别谓语，保旁白桃子身份和人物未踢后识别；仍原智慧打败、分一块、道歉与归还物品结语，不改变桃的来源或新造食物。'
 else:
  current=NEW149
  assert '他' not in current and '右' not in current and '双胞胎' not in current and '左脚' not in current
  assert current.count('小熊')==prior.count('小熊') and current.count('左边')==prior.count('左边')
  reason='已由末文明确的两只兔是姐姐/妹妹：个体用她或角色名，两个兔共同答熊用她们；动物群含未知性别小熊用它们。乖乖观察、回忆、报信、抬脚的主语/标记对象明确，姐姐回忆后相认保原。不补妹妹右脚、不称双胞胎、不改天掉兔或相认机制/结果；末它们保动物群泛指不新计参与者。另理断句和已知主语省略。'
 assert not any(s in current for s in TAGS) and '\r' not in current and current.count('“')==current.count('”')
 r.update({'prior_candidate_file':str(PRIOR.relative_to(ROOT)),'prior_candidate_file_sha256':sha(PRIOR.read_bytes()),'prior_candidate_line':line,'prior_candidate_row_sha256':objsha(r0),'prior_candidate_body_sha256':sha(prior),'prior_candidate_body':prior,'prior_editor_operations':r0['operations'],'body_raw':current,'body_raw_sha256':sha(current),'candidate_characters':len(current),'operations':ops(r0['original_body'],current),'operations_from_prior':ops(prior,current),'full_unified_diff':''.join(difflib.unified_diff(r0['original_body'].splitlines(keepends=True),current.splitlines(keepends=True),fromfile='original',tofile='editor-followup-v3')),'full_unified_diff_from_prior':''.join(difflib.unified_diff(prior.splitlines(keepends=True),current.splitlines(keepends=True),fromfile='editor-v1',tofile='editor-followup-v3')),'prior_event_roles_numbers_ending_preservation_note':r0['event_roles_numbers_ending_preservation_note'],'event_roles_numbers_ending_preservation_note':reason,'editor':'legacy_review AI localized followup after root source/content feedback','editor_is_not_independent_approver':True,'independent_review_pass':False,'training_ready':False,'deployment':False,'local_only':True,'new_parent_count':0})
 out.append(r)
OUT.mkdir(exist_ok=False)
p=OUT/'bodies.actual2.local-only.candidate.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
 for r in out:f.write(canon(r)+'\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'rows':len(out),'sha256':sha(p.read_bytes()),'source_lines':[r['upload_source_line_one_based'] for r in out],'independent_review_required':True,'new_parents':0}))
