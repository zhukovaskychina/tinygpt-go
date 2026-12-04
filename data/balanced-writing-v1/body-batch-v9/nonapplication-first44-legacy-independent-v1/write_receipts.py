from pathlib import Path
from datetime import datetime
from collections import Counter
import json,hashlib,difflib
OUT=Path(__file__).parent
INPUT=Path('data/balanced-writing-v1/body-batch-v9/first100-full-review-input-v1/all100.full-review.input.jsonl')
sha=lambda b:hashlib.sha256(b).hexdigest()
can=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
objsha=lambda v:sha(can(v).encode())
assert sha(INPUT.read_bytes())=='e428ec56cb2aaa864a6ff782ca3137e98f17063240afa154b936e6d120858af8'
allrows=[json.loads(x) for x in INPUT.read_text().splitlines()]
rows=[r for r in allrows if r['sequence']<=50 and r['job']['metadata']['genre']!='应用文'];assert len(rows)==44
notes={}
for n in ['manual-notes-first20.txt','manual-notes-last24.txt']:
 for s in (OUT/n).read_text().splitlines():
  seq,d,q,why,cat=s.split('|');assert int(seq) not in notes;notes[int(seq)]=(d,q,why,cat)
assert set(notes)=={r['sequence'] for r in rows}
ops={
9:[('墙上的灯影晃来晃去，把水波映得亮晶晶的。','水波映着灯光，在墙上映出晃动的亮纹。','按源已给水波与墙亮纹写清照映关系，不将墙影作发光源。')],
10:[('我踮起脚尖，看见铅笔在门边的纸条上划出一道歪歪扭扭的新线。','我忍不住踮起脚尖。','先表露踮脚，不先记录错误身高。'),('“别动！”爸爸提醒道。','“脚跟放平！”爸爸提醒道。','明确父亲发现踮脚后的提醒，与源已给动作一致。'),('我悄悄把脚跟放平，低头看上次留下的旧线','我把脚跟放平，爸爸才在纸条上画下新的身高线。我低头看上次留下的旧线','先放平再画线，保旧新线比较。')],
19:[('："‘三’，就是三楼。”','：“三，就是三楼。”','修ASCII开引号与中文闭引号配对，不改楼层。'),('我顺着楼梯往下走，脚步轻快。','我沿着三楼的走廊往前走，脚步轻快。','目标三楼302，不从已确认三楼再向下找；保源认路地点。'),('“叮咚——"','“叮咚——”','修中文开引号配对。'),('门开了，奶奶笑着接住我：“对啦，就是这儿！”','门开了，亲戚笑着迎接我们。奶奶点点头：“对啦，就是这儿！”','源为去亲戚家，明确亲戚迎接、奶奶仍同行，不使奶奶突然变屋内迎客者。')],
21:[('看着我们俩并排坐在桌边，我忽然觉得','我们俩并排坐在桌边，看着小鸭和胖鹅，我忽然觉得','厘清第一人称看两个面团作品的视角，不定性自己不能看自己。')],
22:[('两个小月牙都留在了苹果上','两个小月牙都留在了我的记忆里','吃完后果核已入桶，结尾转留记忆，不声称苹果仍留着完整缺口。')],
25:[('爸爸指着围栏外喊','爸爸指着喷泉喊','直接指对象喷泉，不混内外相对方位。'),('她刚才跑开的样子还在池水里晃','她的倒影还在波纹里晃','倒影是当前人物被波纹扰动，不存先前跑动作。')],
26:[('“啊——"','“啊——”','仅配对童话的引号。')],
30:[('又突然从袖口变出一朵皱巴巴的纸花','又突然从一个小纸盒里变出一朵皱巴巴的纸花','统一为后文已经给出的盒底暗格机关，不另造第二朵花或袖内传送。'),('掏出一个小纸盒','拿起刚才的小纸盒','揭秘同一表演道具，保先猜再展示机关。')],
33:[('小杰','朋友','源只给关系称呼且不额外起姓名，换回朋友；不当真实隐私泄露。')],
35:[('纸袋里的黑影立刻跟着我的脚步挪到了墙边','地上的影子立刻跟着我的脚步挪到了墙边','影子并未被装进袋再逃出，保源实际观察。'),('原来影子是长在身上的呀','原来我的影子一直跟着我的动作变呀','儿童发现限定可见动作关系，不写真正生长在人体。')],
38:[('我举着那本刚包好书的书，眼睛亮晶晶地指着封面','我举着那张旧包装纸，眼睛亮晶晶地指着小鱼图案','先看已给纸上印花，再量折包书最后发现鱼在背面，修阶段/位置并删病句。')],
43:[('外婆用指甲细细划出了几道浅浅的刻线','这里有外婆做的几道浅浅的刻线','保已给内壁自用刻线，删除指甲刻硬搪瓷机制，不编制线工具。'),('却比任何工厂打的刻度都准','却正合她平时量米的习惯','不将家用习惯夸成未经测量的精度全称比较。'),('倒进大盆时，她手腕一抖，多余的米粒“哗啦”一声落回袋里','倒进大盆时，她手腕轻轻一转，米粒“哗啦”一声落进盆里','统一给定目的地盆，不同时从杯分流多余米回袋。')],
45:[('那双手稳稳地托着木偶的腰，另一只手','其中一只手稳稳地托着木偶的腰，另一只手','一双手分工托腰转扇，避免数成三只，不添加操偶人。')],
46:[('我们退到围栏外的台阶上，不再往里走','我们就在围栏外的台阶上停下，不往里走','明确一直在外观察，不暗示已入设备区域后退出。')],
50:[('随即也学起我读书时挠头的模样','也先问我能不能学我挠头的样子。我笑着点头，他才学起我读书时挠头的模样','源明确双方先征同意，此处补父亲征询孩子的已授权情境步骤，保同场游戏。'),('没有人拿这些动作开玩笑，更没人偷偷举起手机录像','大家的打趣都很友善，更没有人偷偷举起手机录像','不否定前文模仿打趣，而明确友善非嘲笑。')]
}
refs=[{'title':'UW–Madison物理博物馆：Subtractive Color Mixing','url':'https://www.physics.wisc.edu/ingersollmuseum/exhibits/opticscolor/subcolormix/','support':'透明色片叠加按选择吸收/共同透射解释，不能直接套加色。'},{'title':'Institute of Physics：Understanding colours','url':'https://spark.iop.org/understanding-colours','support':'用具体滤色片和光源做实验；滤片不将所有入射光染成自身颜色。不能凭故事确定未知糖纸的精确输出色。'}]
reviews=[];edits=[];isolated=[];files={};file_rows={}
for row in rows:
 seq=row['sequence'];j=row['job'];m=j['metadata'];raw=row['raw'];body=row['body_raw'];d,q,why,cat=notes[seq]
 assert body==raw['raw_text'] and sha(body.encode())==row['body_raw_sha256'] and q in body,(seq,q)
 assert raw['job_id']==j['id'] and raw['job_sha256']==objsha(j) and raw['input_sha256']==objsha({'system':j['system'],'prompt':j['prompt']})
 assert raw['finish_reason']=='eos' and raw['observed_stop_token_id'] in raw['effective_eos_token_ids']
 for pk,hk in [('source_raw_file','source_raw_file_sha256'),('source_jobs_file','source_jobs_file_sha256')]:
  p=Path(row[pk]);key=str(p)
  if key not in files:
   b=p.read_bytes();files[key]=sha(b);file_rows[key]={objsha(r) for r in map(json.loads,b.decode('utf-8-sig').splitlines())}
  assert files[key]==row[hk] and (objsha(raw) if pk=='source_raw_file' else objsha(j)) in file_rows[key]
 r={'sequence':seq,'document_id':j['id'],'parent_document_id':m['original_work_id'],'grade':m['grade'],'grade_basis':m['grade_basis'],'genre':m['genre'],'artifact_scope':m['artifact_scope'],'title':m['title'],'body_raw':body,'body_raw_sha256':row['body_raw_sha256'],'decision':d,'reviewer':'Codex /root/legacy_review AI independent full-text review; not human review or teacher self-review','full_body_read':True,'source_intent_read':m['content_brief'],'literal_evidence':q,'semantic_reason':why,'finding_category':cat,'source_input_file':str(INPUT),'source_input_file_sha256':sha(INPUT.read_bytes()),'source_input_row_sha256':objsha(row),'source_raw_file':row['source_raw_file'],'source_raw_file_sha256':row['source_raw_file_sha256'],'source_raw_row_sha256':objsha(raw),'source_jobs_file':row['source_jobs_file'],'source_jobs_file_sha256':row['source_jobs_file_sha256'],'source_job':j,'source_job_sha256':objsha(j),'input_sha256':raw['input_sha256'],'finish_reason':raw['finish_reason'],'observed_stop_token_id':raw['observed_stop_token_id'],'scope_policy_sha256':m['scope_policy_sha256'],'body_content_review_pass':d=='accept','source_detail_fulfillment_not_inferred_from_accept':True,'original_raw_unchanged':True,'query_review_pass':False,'training_ready':False,'deployment':False}
 if seq==49:r['external_primary_check']=refs;r['uncertainty']='不声称所有非理想色片观察绝对不可能；未给具体糖纸透射/光源数据，不将想象色效当经验证光学。'
 reviews.append(r)
 if d=='reject':isolated.append({**r,'disposition':'isolate_original; no rewrite emitted','local_repair_limit':'核心检查对象/动作机制或色片效应为文章主线，多段改写超本轮忠实校对；交root复核，不补未知科学事实。'});continue
 if d=='accept':continue
 assert seq in ops
 new=body;changes=[]
 for before,after,reason in ops[seq]:
  assert before in new,(seq,before)
  expected=new.count(before)
  # Only extra-name case intentionally has two literal occurrences; every replacement has its own coordinates.
  assert expected==1 or seq==33
  for _ in range(expected):
   pos=new.index(before);new=new[:pos]+after+new[pos+len(before):];changes.append({'before':before,'after':after,'start_in_previous_text':pos,'end_in_previous_text':pos+len(before),'reason':reason})
 single=''.join(x.strip() for x in new.replace('\r','').split('\n') if x.strip())
 diff=[{'tag':t,'before_start':a,'before_end':b,'after_start':c,'after_end':z,'before':body[a:b],'after':new[c:z]} for t,a,b,c,z in difflib.SequenceMatcher(None,body,new,autojunk=False).get_opcodes() if t!='equal']
 edits.append({'document_id':j['id']+'-local-editor-v1','parent_document_id':m['original_work_id'],'grade':m['grade'],'genre':m['genre'],'artifact_scope':m['artifact_scope'],'title':m['title'],'body_before_raw':body,'body_after_raw':new,'body_before_raw_sha256':sha(body.encode()),'body_after_raw_sha256':sha(new.encode()),'body':single,'body_sha256':sha(single.encode()),'raw_to_body_adapter':'strip/join nonempty lines; raw paragraphs separately retained; no truncation','source_input_file_sha256':sha(INPUT.read_bytes()),'source_input_row_sha256':objsha(row),'source_job_sha256':objsha(j),'source_raw_file_sha256':row['source_raw_file_sha256'],'original_review':r,'editing_operations':changes,'complete_character_diff':diff,'full_unified_diff':''.join(difflib.unified_diff(body.splitlines(keepends=True),new.splitlines(keepends=True),fromfile=j['id']+'/raw',tofile=j['id']+'/edited')),'edit_scope':'bounded local copyedit; source-based action bridges explicitly documented','creative_adaptation':False,'editor_independent_approval':False,'body_review_pass':False,'query_review_pass':False,'new_parent_created':False,'independent_full_body_review_required':True,'training_ready':False,'deployment':False})
def write(n,rs):
 p=OUT/n
 with p.open('x',encoding='utf-8',newline='\n') as f:
  for r in rs:f.write(can(r)+'\n')
 return sha(p.read_bytes())
outputs={}
for n,rs in [('original-reviews.actual44.jsonl',reviews),('local-edits.actual15.candidate.jsonl',edits),('isolated.actual2.jsonl',isolated),('external-primary-checks.jsonl',refs)]:outputs[n]=write(n,rs)
manifest={'finished_at':datetime.now().astimezone().isoformat(timespec='seconds'),'input':str(INPUT),'input_sha256':sha(INPUT.read_bytes()),'selection':'sequence<=50 and genre!=应用文','reviewed_full_bodies':44,'excluded_application_sequences':[r['sequence'] for r in allrows if r['sequence']<=50 and r['job']['metadata']['genre']=='应用文'],'original_decisions':dict(Counter(r['decision'] for r in reviews)),'grades':dict(Counter(r['grade'] for r in reviews)),'scopes':dict(Counter(r['artifact_scope'] for r in reviews)),'local_edit_candidates':len(edits),'isolated':len(isolated),'edited_independently_approved':0,'new_parent_or_independent_works_claimed':False,'source_files':files,'outputs':outputs,'script_sha256':sha(Path(__file__).read_bytes()),'GPU_calls':0,'new_cards':0,'worker_environment_changes':0,'raw_modified':False,'training_ready':False,'deployment':False}
(OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(manifest,ensure_ascii=False,indent=2))
