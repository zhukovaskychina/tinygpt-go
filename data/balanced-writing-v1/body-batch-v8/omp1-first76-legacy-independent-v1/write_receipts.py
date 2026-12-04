from pathlib import Path
from datetime import datetime
from collections import Counter
import json,hashlib,difflib
OUT=Path(__file__).parent
INPUT=Path('data/balanced-writing-v1/body-batch-v8/qwen35-omp1-152-review-input-v1/first76.full-review.input.jsonl')
sha=lambda b:hashlib.sha256(b).hexdigest()
can=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
objsha=lambda v:sha(can(v).encode())
assert sha(INPUT.read_bytes())=='bd9ac2348f9efddaeaa2383928553d34121809d27ebcbf249f193dfbe993c0c7'
rows=[json.loads(x) for x in INPUT.read_text().splitlines()];assert len(rows)==76
notes={}
for n in ['manual-notes-001-025.txt','manual-notes-026-050.txt','manual-notes-051-076.txt']:
 for s in (OUT/n).read_text().splitlines():
  seq,decision,quote,reason,category=s.split('|');assert int(seq) not in notes;notes[int(seq)]=(decision,quote,reason,category)
assert set(notes)==set(range(1,77))
# Finite edits authored from actual source paragraphs; title deletion is only exact known title+blankline.
ops={
8:[('，养胃','','删除未经核实的健康效果，保趁热喝的普通话语。')],
10:[('卡扣咬合','卡扣松开','拧开对应卡扣松开，避免闭合机制反向。'),('倒水时不会划到嘴唇','喝水时不会划到嘴唇','杯口接触嘴唇的活动是喝水，不是倒水。')],
12:[('那原本该端正的一捺','那原本该平直的一横','福字没有捺，保留原写歪一笔的情节而改为已有横画。')],
16:[('挑了一句最难读的段落再试一次','挑了最难读的一句再试一次','统一句与段落的单位，不增加新朗读事件。')],
19:[('亲戚告诉我，这竹子不用胶水粘合，靠的是根须和泥土的力气，所以几十年都不会腐烂。','','删源卡明确禁止且无据的根须/不腐保证，不新编篱笆结构方法。')],
20:[('这时候才闻到一股清甜的香气，不是叶子自己发出的光，而是花朵散发出来的味道，顺着风轻轻钻进鼻子里。','这时候才闻到花朵散发出的清甜香气，顺着风轻轻钻进鼻子里。','删除气味与光的不当类别比较和漏入的源卡禁语，保闻花香。')],
21:[('不动了，只留下细细的须尖点着水面','不动了，细足轻轻搭在叶面上','已明示蜻蜓停在荷叶，限定足落叶而不写触须点水。')],
24:[('有一次我不小心把脸蹭脏了','有一次我不小心扯破了它肩头的布','按原已给左肩补丁与妈妈缝补，修正我的脸脏与针线对象/因果错配。')],
27:[('在阳光下微微颤动','在薄雾中微微颤动','后文才鱼肚白日出，保同早晨先雾后阳光，不更改天气过程。')],
30:[('记得那天在拥挤的车站，我盯着窗外飞驰而过的绿树发呆','记得那天，车驶离拥挤的车站后，我坐在车里，盯着窗外飞驰而过的绿树发呆','明确是车离站后的车窗视点，不编具体铁路/公交类型。')],
33:[('tales','故事','中文叙事中无解释英语残留改中文同义。'),('棉花要常换洗','枕套要常换洗','限定清洗对象枕套，不给所有填充棉规定常洗。')],
37:[('外婆凑上前，压低声音却字字清晰：“别急着浇水，先放阴凉处晾两天，等伤口干了再埋土里。要是叶子耷拉了，就别管它，那是它在适应新环境呢。”','','官方月季嫩枝方法要求及时插、保湿，删除晾干与叶蔫不管的错误方法，不塞新技术教程。'),('却总愿意把最细致的照料方法告诉别人','却总愿意和邻居分享养花的乐趣','删掉具体错法后不再夸已交代细致正确方法，保邻里热心主题。')],
41:[('回家路上，他怕你感冒，就把湿衣服脱下来，让我赶紧缝好。','回到家，我发现这件外套的袖口破了，就赶紧把破处缝好。','按已给外套袖口补丁及当晚缝针事实，修湿衣用针线/防感冒的错因果；补因果桥有据编辑待独审。')],
44:[('妈妈在台下轻轻拍了拍我的肩膀','妈妈来到幕布后，轻轻拍了拍我的肩膀','明确母亲到我所处幕后再触肩，修同刻空间衔接。'),('“大家好，今天我想分享的是……"','“大家好，今天我想分享的是……”','修配对中文引号，内容不改。')],
50:[('为了不让笔尖戳破纸板，我特意把线条画得粗一些。','我轻轻地画，生怕笔尖用力戳破纸板。','不用画粗线作为防戳破机制，仅说明轻画动作。')],
55:[('刚出大门','刚离开门口','向小区内楼下回家不写向外出大门，保持门口起点。'),('妈妈，这朵花比昨天开得更大了','您看，这朵花比昨天开得更大了','表弟对我的母亲用尊称，不自造姨妈还是姑妈身份。'),('爸爸，你看，那根树枝上好像多了一只小鸟窝','您看，那根树枝上好像多了一只小鸟窝','表弟对我的父亲用尊称，避免把表兄弟写成共享父母。')],
56:[('那支彩笔的笔芯已经短得几乎看不见，只剩下一个小小的金属头','那支彩笔的笔芯已经比刚开始时短了一截','保消耗变短，不编与笔芯磨损不清的金属结构。'),('两支手','两个人','手的量词不为支，直接保两人共同画。'),('收拾好剩下的颜料','收拾好剩下的画具','原工具彩笔不新增颜料。'),('那幅未干的画','那幅刚画好的画','不凭彩笔磨短同时给湿颜料属性。')],
62:[('没人急着赶路，','','前句已写脚步匆匆，删相反全称断言，保不同人正常行走。')],
65:[('手指轻轻按住琴孔，让声音','声音','停吹已止音，删按孔决定瞬间止音的误示。'),('他把口琴合拢','他把口琴仔细收好','收好口琴不写刚性乐器合拢，不新编盒子。')],
68:[('教室里安静了一瞬','走廊里安静了一瞬','统一仍在走廊展板旁的活动位置。')],
72:[('只要用清水一冲，或者等它自然风干，一切都会恢复原样','等它自然风干，字迹就会慢慢淡去','水写靠湿干对比，不是冲水即恢复干布。'),('用清水打湿，一遍遍临摹老师的范字','用毛笔蘸上清水，一遍遍临摹老师的范字','局部蘸水写，不先湿透整布失去对比。'),('看着湿漉漉的布面上','看着布面上','避免全布预先湿透。'),('我会把写过的部分轻轻卷起，挂在通风处晾干。','我会把水写布平铺在通风处晾干，等干透后再卷起收好。','照原卡平铺晾干再收，保反复练习主题。')],
73:[('那是被无数支笔尖摩擦过的勋章','那是在地面上反复摩擦留下的痕迹','粉笔自身作为笔摩擦地面消耗，不写被其他笔尖磨损。')]
}
external=[{'title':'上海市农业农村委员会：月季花怎样进行扦插繁殖？','url':'https://nyncw.sh.gov.cn/bwbdzzl/20190128/0009-113636.html','evidence':'嫩枝随剪随插，插后浇水与遮阳保湿；不支持剪下晾两天、蔫叶不管。'},{'title':'湖南省林业局：月季的水插快速繁殖法','url':'https://lyj.hunan.gov.cn/tslm_71206/lykp/syjs/201512/t20151227_2607509.html','evidence':'所述健康当年枝修剪后立即扦插；与把月季枝作为需先晾干的多肉式处理不同。'}]
reviews=[];edits=[];isolated=[];sources={}
source_deviations={7:'原卡纸条祝愿未明确写出；叙事本身可成立。',9:'精简自己再帮助慢伙伴的角色动作反转。',16:'原介绍作品练习变为朗读课文，身体自感主题仍可用。',23:'未明确记录自己的过程文字，正文叙述可成立；不是给实际输入图像作观察。',36:'工具所有权、归还方向与颜料管/水彩笔多次混淆。',43:'保秘密惊喜变隐瞒作者与虚构作画时间，源不代画条件也不清。',51:'老师全班回顾改同桌指点；花开改绿萝新叶。',54:'成人帮助未直接写出，明示接温水，不能断言独碰开水。',61:'标题/掌声活动却明说不鼓掌，且强撑奖励压过身体边界。',64:'家人幼时昵称起源改成三年级老师同学起名。',67:'核心换楼层视点写成投影随人移动，且回家上楼路线变出门。',68:'听别人注意自己的颜色改为自己发现阴影。',69:'源分袋存放改一个分格袋，结构实际可实现，非硬知识错。',75:'源只确认一种其余描述，实际另点牵牛雏菊名，不作为种类辨识通过证据。'}
for row in rows:
 seq=row['sequence'];j=row['job'];raw=row['raw'];m=j['metadata'];body=row['body_raw'];decision,quote,reason,cat=notes[seq]
 assert body==raw['raw_text'] and sha(body.encode())==row['body_raw_sha256']
 assert raw['job_sha256']==objsha(j) and raw['input_sha256']==objsha({'system':j['system'],'prompt':j['prompt']})
 assert raw['job_id']==j['id'] and raw['finish_reason']=='eos' and raw['observed_stop_token_id'] in raw['effective_eos_token_ids']
 assert quote in body,(seq,quote)
 for pk,hk in [('source_raw_file','source_raw_file_sha256'),('source_jobs_file','source_jobs_file_sha256')]:
  p=Path(row[pk]);b=p.read_bytes();assert sha(b)==row[hk];sources[str(p)]=sha(b)
  assert (objsha(raw) if pk=='source_raw_file' else objsha(j)) in {objsha(x) for x in map(json.loads,b.decode('utf-8-sig').splitlines())}
 prefix=body.startswith(m['title']+'\n\n')
 r={'sequence':seq,'document_id':j['id'],'parent_document_id':m['original_work_id'],'original_work_id':m['original_work_id'],'grade':m['grade'],'grade_basis':m['grade_basis'],'genre':m['genre'],'artifact_scope':'完整叙事/描写习作','title':m['title'],'body_raw':body,'body_raw_sha256':row['body_raw_sha256'],'decision':decision,'reviewer':'Codex /root/legacy_review AI independent full-text reading; not teacher self-review or expert certification','full_body_read':True,'actual_source_intent_read':m['content_brief'],'literal_evidence':quote,'semantic_reason':reason,'finding_category':cat,'title_prefix_present':prefix,'source_card_detail_note':source_deviations.get(seq),'source_card_detail_pass_not_inferred_from_body_accept':True,'input_file':str(INPUT),'input_file_sha256':sha(INPUT.read_bytes()),'input_row_sha256':objsha(row),'source_raw_file':row['source_raw_file'],'source_raw_file_sha256':row['source_raw_file_sha256'],'source_raw_row_sha256':objsha(raw),'source_jobs_file':row['source_jobs_file'],'source_jobs_file_sha256':row['source_jobs_file_sha256'],'source_job_sha256':objsha(j),'source_job':j,'input_sha256':raw['input_sha256'],'scope_policy_sha256':m['scope_policy_sha256'],'finish_reason':raw['finish_reason'],'observed_stop_token_id':raw['observed_stop_token_id'],'raw_unchanged':True,'query_review_pass':False,'training_ready':False,'deployment':False}
 if seq==37:r['external_primary_check']=external
 reviews.append(r)
 if decision=='reject':isolated.append({**r,'disposition':'isolate_original_task; no rewritten candidate emitted','reason_no_local_edit':'核心角色、所有权或核心物理/主题链需要重构；保实际失败，不用换题或替换整剧情追认。'});continue
 if decision=='accept':continue
 new=body;changes=[]
 proposed=[]
 if prefix:proposed.append((m['title']+'\n\n','','只删除对应真标题前缀；格式问题单列，正文段落保留。'))
 proposed+=ops.get(seq,[])
 assert proposed,(seq,'missing_explicit_edit')
 for before,after,why in proposed:
  assert new.count(before)==1,(seq,before);start=new.index(before);new=new.replace(before,after,1);changes.append({'before':before,'after':after,'start_in_previous_text':start,'end_in_previous_text':start+len(before),'reason':why})
 single=''.join(x.strip() for x in new.replace('\r','').split('\n') if x.strip())
 ds=[{'tag':t,'before_start':a,'before_end':b,'after_start':c,'after_end':d,'before':body[a:b],'after':new[c:d]} for t,a,b,c,d in difflib.SequenceMatcher(None,body,new,autojunk=False).get_opcodes() if t!='equal']
 edits.append({'document_id':j['id']+'-local-editor-v1','parent_document_id':m['original_work_id'],'original_work_id':m['original_work_id'],'grade':m['grade'],'genre':m['genre'],'artifact_scope':r['artifact_scope'],'title':m['title'],'body_before_raw':body,'body_after_raw':new,'body_before_raw_sha256':sha(body.encode()),'body_after_raw_sha256':sha(new.encode()),'body':single,'body_sha256':sha(single.encode()),'raw_to_body_adapter':'join stripped nonempty lines; raw paragraphs retained; no truncation','source_input_row_sha256':objsha(row),'source_input_file_sha256':sha(INPUT.read_bytes()),'source_job_sha256':objsha(j),'source_raw_file_sha256':row['source_raw_file_sha256'],'original_review':r,'editing_operations':changes,'complete_character_diff':ds,'full_unified_diff':''.join(difflib.unified_diff(body.splitlines(keepends=True),new.splitlines(keepends=True),fromfile=j['id']+'/raw',tofile=j['id']+'/edited')),'edit_scope':'bounded local copyedit; all semantic bridges and removals explicit in operations','creative_adaptation':False,'editor_independent_approval':False,'body_review_pass':False,'query_review_pass':False,'independent_full_body_review_required':True,'new_parent_created':False,'training_ready':False,'deployment':False})
def write(n,rs):
 p=OUT/n
 with p.open('x',encoding='utf-8',newline='\n') as f:
  for r in rs:f.write(can(r)+'\n')
 return sha(p.read_bytes())
outputs={}
for n,rs in [('original-reviews.actual76.jsonl',reviews),(f'local-edits.actual{len(edits)}.candidate.jsonl',edits),(f'isolated.actual{len(isolated)}.jsonl',isolated)]:outputs[n]=write(n,rs)
outputs['external-primary-checks.jsonl']=write('external-primary-checks.jsonl',external)
manifest={'finished_at':datetime.now().astimezone().isoformat(timespec='seconds'),'input':str(INPUT),'input_sha256':sha(INPUT.read_bytes()),'actual_full_bodies_read':76,'original_decisions':dict(Counter(x['decision'] for x in reviews)),'finding_categories':dict(Counter(x['finding_category'] for x in reviews if x['decision']!='accept')),'title_prefix_parents':sum(x['title_prefix_present'] for x in reviews),'local_edit_candidates':len(edits),'isolated':len(isolated),'local_edits_independently_approved':0,'natural_queries_authored':0,'new_parent_or_independent_work_count_claimed':False,'source_files':sources,'outputs':outputs,'script_sha256':sha(Path(__file__).read_bytes()),'GPU_calls':0,'teacher_code_or_environment_changes':0,'raw_modified':False,'training_ready':False,'deployment':False}
(OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(manifest,ensure_ascii=False,indent=2))
