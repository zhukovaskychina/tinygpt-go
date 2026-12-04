"""Explicit local edits for previously independently reviewed minor cases; no auto approval."""
from pathlib import Path
from datetime import datetime
from collections import Counter
import json,hashlib,difflib
OUT=Path(__file__).parent
BASE=Path('data/balanced-writing-v1/body-batch-v5/remaining200-independent-review-inputs')
source=BASE/'legacy_review.input.actual100.jsonl';reviews=BASE/'legacy_review.reviews.actual.jsonl'
sha=lambda b:hashlib.sha256(b).hexdigest()
canonical=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
objsha=lambda x:sha(canonical(x).encode())
assert sha(source.read_bytes())=='6f97e08d16adf0a3ee67b5b3abb7fc464a6b60e48942cbf00a0b70a4b94cc43c'
assert sha(reviews.read_bytes())=='66fecca7245e091927fe3d5a3cc672062dc9e8fa8e295c00df125d95a536d01a'
rows={r['document_id']:r for r in map(json.loads,source.read_text().splitlines())};rs=[r for r in map(json.loads,reviews.read_text().splitlines()) if r['decision']=='minor_edit'];assert len(rs)==18
# Every operation explicitly authored after reading the actual full body and source card.
edits={
 'body-v5-2-005':[('我们从远处走来，听到的脚步声渐渐变小','有人从我们身旁走过，脚步声渐渐变小','把逐渐远去的脚步明确为旁人，保留小区灯叶场景和旁观位置。')],
 'body-v5-1-022':[('今天是轮到小华做值日组长','今天轮到小华做值日组长','删去是轮到的病句冗字。')],
 'body-v5-2-021':[('仿佛在跳动的舞蹈','仿佛在跳舞','修正残缺动宾搭配，保留芦苇拟人。')],
 'body-v5-3-025':[('，就像在给书拍照留念','','删去看见封面与拍照记录之间无共同特征的赘喻，不另造功能。')],
 'body-v5-1-033':[('不是搓圆了就是刻坏了','不是搓不圆，就是刻坏了','搓圆为目标，失败应是搓不圆；不改变朋友示范的片段。')],
 'body-v5-2-032':[('走出校门','走进校门','到校后走向校内运动场，修正进出方向词。')],
 'body-v5-3-030':[('通过这个实验，我知道了放大镜可以让我们更仔细地观察到平时看不见的东西。通过这次观察，我对放大镜有了更深的理解。','','后文仍完整总结观察功能，去掉相邻两层重复总结，不改观察与距离事实。')],
 'body-v5-0-036':[('她当时说的话是：‘我觉得这次的活动真的很有意义。’','她确认的大意是：她觉得这次活动很有意义。','按原卡明确是已由本人确认的大意，用间接转述，取消逐字引号。'),('谢谢你帮我纠正，我也很高兴你能这么认真地记录我们的对话。','谢谢你认真核对我们的谈话记录。','本次全文复读发现道谢方向也含糊：是我记错、她帮核对，不能让她反谢我纠正她；改为感谢认真核对这一已发生动作。')],
 'body-v5-0-051':[('虽然没有用劳动来做一个宏大的总结，但我们觉得这样处理已经足够了。','','删去漏入正文的写作卡元指令，保留报告松椅未假修的事件。')]
}
# Exact signature/date evidence from source content_brief, never from inferred current date.
footers={
 'body-v5-5-001':('同学','5月7日'),
 'body-v5-5-006':('同学','5月12日'),
 'body-v5-5-009':('手工小组','5月15日'),
 'body-v5-5-014':('班长','5月20日'),
 'body-v5-5-017':('图书角小组','5月23日'),
 'body-v5-5-019':('展示小组','5月25日'),
 'body-v5-5-025':('展示小组','6月1日'),
 'body-v5-5-028':('班委','6月4日')}
queries={
 'body-v5-2-005':('写一段傍晚小区的景色。','写一段小区傍晚的景色，写路灯亮起、树叶的颜色和渐渐远去的脚步声。'),
 'body-v5-5-001':('帮我写张归还跳绳的便条。','写张便条告诉小明，借他的跳绳已收好，明早在教室归还，急用时可请班长转告。'),
 'body-v5-5-006':('帮我写张感谢图书角伙伴的卡片。','写张感谢卡，谢谢图书角伙伴帮我找到并借到想读的书，告诉他们下次分享会我会带来。'),
 'body-v5-5-009':('帮我写一则交换书签活动的通知。','写则通知，邀请同学明天午间课后在教室自愿交换自制书签，要先介绍并征得双方同意。'),
 'body-v5-5-014':('写一则活动结束后清理教室的通知。','写则通知，提醒明天下午活动后按桌组收纸屑、还工具、查地面，别组物品交值日生。'),
 'body-v5-5-017':('帮我写一则图书角暂停借书的通知。','写则图书角通知：明天整理书架暂停借出一天，已借书可登记归还，后天恢复借书。'),
 'body-v5-1-022':('写一篇《我们的值日组长》的写人作文。','写一篇值日组长的作文，写小华分配工具和任务、发现少了扫帚后调整安排的小事。'),
 'body-v5-2-021':('写一段河边芦苇的景色。','写一段河边的景色，描写临水成丛的芦苇、风中的摆动和阳光下的叶子。'),
 'body-v5-5-019':('帮我写一封邀请同学分享旧物故事的信。','写封邀请信，请同学自愿在下周午间到教室，用画图介绍家中普通旧物，并提前告知是否参加。'),
 'body-v5-5-025':('写一份爱护公共展示品的倡议书。','写份倡议书，提醒参观时先看说明，只碰允许触摸的展品，发现松动要告诉管理人员。'),
 'body-v5-3-025':('写一段介绍我的书套的话。','写一段我的透明书套，介绍贴合书本的折边、能看见封面的透明面和取下时的注意事项。'),
 'body-v5-1-033':('写一段耐心教我做手工的朋友。','写一段朋友教我做橡皮泥手工的情景，写我做不好时，小明怎样示范搓球和刻花纹。'),
 'body-v5-2-032':('写一篇《晨雾渐散的运动场》的作文。','写一篇晨雾渐散的运动场，写近处跑道线和远处球门逐渐清晰，同学们开始活动的情景。'),
 'body-v5-5-028':('写一份交换植物观察心得的活动安排。','写份班会交流安排，提醒大家带真实观察记录，分清观察与猜测，最后汇总待查问题。'),
 'body-v5-3-030':('写一篇介绍放大镜的作文。','写一篇我的放大镜，描写镜片、框和短柄，再写我用它观察书页和蚂蚁的经历。'),
 'body-v5-0-036':('写一篇采访后核对记录的作文。','写一篇采访汇总的小事，写我发现记录有误后找小华核对，再按她确认的大意注明转述。'),
 'body-v5-0-051':('写一篇去社区活动室帮忙的作文。','写一篇帮社区活动室整理椅子的作文，写发现椅腿松动后，我报告管理人而没有自己修理。')}
assert set(edits)|set(footers)|{'body-v5-5-030'}=={r['document_id'] for r in rs}
assert set(queries)==set(edits)|set(footers)
candidates=[];receipts=[];deferred=[];qrows=[]
for rev in rs:
 parent=rev['document_id'];s=rows[parent];old=s['body'];new=old;ops=[]
 assert sha(old.encode())==s['body_sha256']==rev['body_sha256']
 assert objsha(s)==rev['source_row_sha256']
 assert s['grade']==rev['grade'] and s['genre']==rev['requested_genre']
 for issue in rev['issues']:
  if issue['quote']:assert issue['quote'] in old
 if parent=='body-v5-5-030':
  deferred.append({'parent_document_id':parent,'grade':s['grade'],'genre':s['genre'],'artifact_scope':rev['artifact_scope'],
   'body_before':old,'body_before_sha256':sha(old.encode()),'source_row_sha256':objsha(s),'source_review_row_sha256':objsha(rev),
   'source_card_brief':s['source_metadata']['content_brief'],'source_review':rev,
   'status':'deferred_missing_actual_timetable','reason':'原卡与正文均无真实分时段表、发布位置或已通知时段证据。只补落款不能使分时段通知自足；不能捏造时刻/附件地址。移除分时段核心会改变原题。整父隔离，等真实时段或另行授权适配。',
   'partial_edit_not_emitted':True,'body_review_pass':False,'query_review_pass':False,'training_ready':False,'deployment':False})
  continue
 for before,after,reason in edits.get(parent,[]):
  assert new.count(before)==1,(parent,before)
  pos=new.index(before);new=new.replace(before,after,1)
  ops.append({'operation':'replace' if after else 'delete','before':before,'after':after,'start_in_previous_text':pos,'end_in_previous_text':pos+len(before),'reason':reason})
 if parent in footers:
  signature,date=footers[parent];brief=s['source_metadata']['content_brief'];assert f'落款{signature}' in brief and f'日期{date}' in brief
  after=f'{signature}，{date}。';pos=len(new);new+=after
  ops.append({'operation':'append','before':'','after':after,'start_in_previous_text':pos,'end_in_previous_text':pos,'reason':'仅补原卡逐字指定的署名与日期，保持单行carrier；不是正式分行排版认证。','source_card_literal_evidence':f'落款{signature}，日期{date}'})
 assert new!=old and '\n' not in new and '\r' not in new
 assert not any(x in new for x in ['【作文】','【对话】','【解题】','【推理】','【工具】','【推导】'])
 # Independently reconstruct every exact operation from original, including bounds.
 replay=old
 for op in ops:
  a,b=op['start_in_previous_text'],op['end_in_previous_text'];assert replay[a:b]==op['before'];replay=replay[:a]+op['after']+replay[b:]
 assert replay==new
 diff=[{'tag':tag,'before_start':a,'before_end':b,'after_start':c,'after_end':d,'before':old[a:b],'after':new[c:d]} for tag,a,b,c,d in difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes() if tag!='equal']
 doc=parent+'-legacy-minor-editor-v1'
 base={'document_id':doc,'parent_document_id':parent,'original_work_id':parent,'grade':s['grade'],'genre':s['genre'],
  'actual_genre':rev['actual_genre'],'artifact_scope':rev['artifact_scope'],'title':s['title'],'split':s['split'],
  'source_file':str(source),'source_file_sha256':sha(source.read_bytes()),'source_row_sha256':objsha(s),
  'source_review_file':str(reviews),'source_review_file_sha256':sha(reviews.read_bytes()),'source_review_row_sha256':objsha(rev),
  'source_card':s['source_metadata'],'scope_policy_sha256':s['source_metadata']['scope_policy_sha256'],
  'body_before_sha256':sha(old.encode()),'body_sha256':sha(new.encode()),'editor':'Codex /root/legacy_review AI; no self independent approval',
  'edit_scope':'faithful_local_copyedit','creative_adaptation':False,'new_parent_created':False,'body_review_pass':False,
  'independent_full_body_re_review_required':True,'final_query_review_required':True,'training_ready':False,'deployment':False}
 c={**base,'body':new,'body_before':old,'parent_review_decision':'minor_edit','editing_operations':ops};candidates.append(c)
 rec={**base,'body_before':old,'body_after':new,'parent_review':rev,'source_row':s,'editing_operations':ops,
  'complete_character_diff':diff,'full_unified_diff':''.join(difflib.unified_diff([old+'\n'],[new+'\n'],fromfile=parent+'/before',tofile=doc+'/after')),
  'author_full_edited_body_reread':True,'author_local_edit_check_is_not_independent_approval':True}
 receipts.append(rec)
 for variant,query in zip(['open_request','grounded_context'],queries[parent]):
  qrows.append({'query_id':doc+'-'+variant,'document_id':doc,'parent_document_id':parent,'original_work_id':parent,
   'grade':s['grade'],'genre':s['genre'],'artifact_scope':rev['artifact_scope'],'title':s['title'],'variant':variant,'final_query':query,
   'final_query_sha256':sha(query.encode()),'body_sha256':sha(new.encode()),'body':new,'body_before_sha256':sha(old.encode()),
   'author_full_body_read':True,'query_review_pass':False,'body_review_pass':False,'final_query_review_required':True,
   'independent_review_of_both_body_and_query_required':True,'new_parent_created':False,'training_ready':False,'deployment':False})
def write(n,rs):
 p=OUT/n
 with p.open('x',encoding='utf-8',newline='\n') as f:
  for r in rs:f.write(canonical(r)+'\n')
 return sha(p.read_bytes())
outputs={}
for name,records in [('bodies.actual17.candidate.jsonl',candidates),('edit-receipts.actual17.jsonl',receipts),('deferred.actual1.jsonl',deferred),('query-variants.actual34.candidate.jsonl',qrows)]:outputs[name]=write(name,records)
manifest={'finished_at':datetime.now().astimezone().isoformat(timespec='seconds'),'original_minor_parents':18,'edited_candidate_parents':17,'deferred_parents':1,
 'unique_parent_count':18,'new_independent_works_created':0,'query_variants':34,'queries_author_independently_approved':0,'edited_bodies_independently_approved':0,
 'source_original_decisions_unchanged':{'accept':63,'minor_edit':18,'reject':19},'source_file':str(source),'source_sha256':sha(source.read_bytes()),'source_review_file':str(reviews),'source_review_sha256':sha(reviews.read_bytes()),
 'grade_counts':dict(Counter(r['grade'] for r in candidates)),'scope_counts':dict(Counter(r['artifact_scope'] for r in candidates)),
 'application_footer_edits':len(footers),'footer_dates_from_frozen_card':True,'application_single_line_content_not_formal_line_layout_certification':True,
 'source_body_or_query_edits_in_place':0,'gpu_calls':0,'teacher_calls':0,'model_changes':0,'training_ready':False,'deployment':False,'outputs':outputs,'script_sha256':sha(Path(__file__).read_bytes())}
(OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(manifest,ensure_ascii=False,indent=2))
