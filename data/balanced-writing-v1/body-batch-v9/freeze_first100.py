"""Freeze individually authored cards and CPU-only teacher jobs; never run a teacher."""
from pathlib import Path
from collections import Counter
import csv,json,hashlib,math,sys
from datetime import datetime
ROOT=Path(__file__).resolve().parents[3];BASE=Path(__file__).parent;OUT=BASE/'first100-frozen-v1'
sys.path.insert(0,str(ROOT/'scripts'))
from prepare_balanced_writing import validate_teacher_job_contract
sha=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
objsha=lambda v:sha(canon(v).encode())
policyfile=ROOT/'data/balanced-writing-v1/scope-v2/contract.json';policy=json.loads(policyfile.read_text(encoding='utf8'));policysha=sha(policyfile.read_bytes())
assert policysha=='9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd'
source=BASE/'cards.first100.revised.tsv';rr=list(csv.DictReader(source.open(encoding='utf8'),delimiter='\t'))
assert len(rr)==100
oldpaths=[ROOT/'data/balanced-writing-v1'/n for n in ['body-batch-v5/frozen/cards.frozen.jsonl','body-batch-v7/cards.actual200.jsonl','body-batch-v8/cards.actual200.jsonl']]
old=[]
for p in oldpaths:
 for row in map(json.loads,p.read_text(encoding='utf8').splitlines()):old.append({'source_file':str(p.relative_to(ROOT)),'source_file_sha256':sha(p.read_bytes()),'source_card_id':row.get('id',row.get('source_card_id')),'source_row_sha256':objsha(row),'title':row['title'],'content_brief':row.get('brief',row.get('content_brief'))})
assert len(old)==700
names=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf8'))['forbidden_entities']
markers=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
cards=[];jobs=[];hashes=[];smallchanges=[]
SYSTEM='你是小学语文离线教材编辑。创作虚构、适龄、自然具体的短文；不冒充真实学生，不写真实未成年人隐私。只输出正文纯文本，可用自然换行分段；不输出JSON、标题、代码围栏或额外讲解。开头选适合本篇的动作、对话、声音、物件细节或场面，不统一从天气与光线写起。不能替换人名复制旧故事，不能靠重复总结填篇幅。'
ANGLES={'记叙':'围绕这次具体经历写出人物行动和实际结果，不另加失败、反转、获奖或万能道理。','写人':'用这位人物的具体动作、话语和我的观察呈现特点，不写成空泛赞美或只写我的经历。','写景':'按位置或时间组织这处景物的具体细节，目光和站位清楚，不强加解决问题的故事。','状物':'以这件物品的具体外形、材料表面和使用观察为主，不编未知构造、数字或神奇功效。','想象':'明确写成虚构童话或幻想，按本情境完成一个具体小目标并收束；魔法不当真实科学知识，不强塞闯关或反转。','应用文':'按本条实际用途写清受众、必要事项、适当结尾和有据署名日期；只写需要的内容，不拉长成作文。'}
for i,x in enumerate(rr,1):
 original=dict(x)
 if i==36:x={**x,'title':'一张没用上的车票'}
 if i==75:x={**x,'title':'细长的琴弓'}
 if x!=original:smallchanges.append({'sequence':i,'before':original,'after':x,'reason':'title wording clarified to match actual unchanged brief; before freeze'})
 grade=int(x['grade']);genre=x['genre'];brief=x['content_brief'];assert 40<=len(brief)<=90
 scope='完整实用文书' if genre=='应用文' else '完整幻想小故事' if genre=='想象' else '低年级短写话（文字情景输入；不宣称图像理解）' if grade<=2 else '完整叙事/描写习作'
 c={'id':f'body-v9-card-{i:04d}','title':x['title'],'grade':grade,'grade_basis':'synthetic reading/writing target, not protagonist age','genre':genre,'artifact_scope':scope,'content_brief':brief,'author':'Codex /root/essay_scale AI; individually authored actual situation, not human/expert certification','source_kind':'synthetic','license':'project-synthetic','scope_policy_sha256':policysha,'stage':'concrete-card-candidate-not-prose','actual_generated_prose':False,'independent_work_proven':False,'author_read_card_and_top2_old_neighbors':True,'independent_card_review_status':'pending coordinator review','original_work_id':f'body-v9-plain-{i:04d}'}
 cards.append(c);cardsha=objsha(c);lo,hi=policy['guidance'][str(grade)][genre]
 prompt=f'请为小学{grade}年级写一份{genre}作品，题目为《{x["title"]}》。这是文字情境：{brief}本篇写作重点：{ANGLES[genre]}'
 if genre!='应用文':prompt+=f'篇幅参考{lo}至{hi}字，只算正文；这是指导，不以无关情节或反复结尾凑数。'
 prompt+='根据本篇内容自然分段，每段推进新内容。可从动作、短对话、声音或眼前细节开头，选合适一种，不必先交代天气时刻。人物用本情境给定的关系称呼，不额外起姓名；过去、现在和计划分清，物品的位置和持有人前后对应。只输出正文纯文本，不重复标题，不输出JSON、提纲、问答、解释或任务标签。'
 cap=500 if grade<=2 or genre=='应用文' else 1100 if grade<=4 else 1500
 j={'id':c['original_work_id'],'task':'writing_body_draft','system':SYSTEM,'prompt':prompt,'max_new_tokens':cap,'temperature':0,'metadata':{'title':c['title'],'grade':grade,'grade_basis':c['grade_basis'],'genre':genre,'artifact_scope':scope,'content_brief':brief,'original_work_id':c['original_work_id'],'source_card_id':c['id'],'source_card_sha256':cardsha,'source_kind':'synthetic','license':'project-synthetic','scope_policy_sha256':policysha,'teacher_model':'Qwen3.5-9B resident native nonthinking, execution controlled by coordinator','output_format':'plain_body','raw_paragraphs_preserved':True,'go_export_single_paragraph':True,'stage':'candidate','actual_generation_completed':False,'teacher_generation_is_not_quality_pass':True,'plan_version':9,'length_band':[lo,hi],'length_is_guidance':True,'independent_work_proven':False}}
 validate_teacher_job_contract(j)
 assert not any(m in j['system']+j['prompt'] for m in markers) and not any(n in j['system']+j['prompt'] for n in names)
 assert '唯一JSON' not in j['system'] and j['metadata']['output_format']=='plain_body'
 jobs.append(j);hashes.append({'job_id':j['id'],'input_sha256':objsha({'system':j['system'],'prompt':j['prompt']}),'job_sha256':objsha(j),'card_sha256':cardsha})
assert Counter(c['grade'] for c in cards)=={1:10,2:13,3:17,4:20,5:20,6:20}
assert len({c['title'] for c in cards})==100 and len({c['content_brief'] for c in cards})==100
def grams(s):return Counter(s[i:i+2] for i in range(len(s)-1) if not any(t in '，。；、：？！《》“”' for t in s[i:i+2]))
rawv=[grams(o['title']+o['content_brief']) for o in old+cards];df=Counter(g for v in rawv for g in v);N=len(rawv)
vs=[{g:n*(math.log((N+1)/(df[g]+1))+1) for g,n in v.items()} for v in rawv];norm=[math.sqrt(sum(n*n for n in v.values())) for v in vs]
def similarity(i,j):return sum(n*vs[j].get(g,0) for g,n in vs[i].items())/(norm[i]*norm[j])
audit=[]
for i,c in enumerate(cards):
 nearest=sorted(((similarity(700+i,j),j) for j in range(700)),reverse=True)[:3]
 audit.append({'source_card_id':c['id'],'card_sha256':objsha(c),'title':c['title'],'content_brief':c['content_brief'],'nearest_old_cards':[dict(old[j],char_bigram_tfidf_cosine=round(sc,6)) for sc,j in nearest],'old_cards_indexed':700,'author_read_top2_full_briefs':True,'author_assessment':'No same concrete event retained after ten whole-situation revisions; shared topics or a standard document purpose do not alone establish same plot. This is author screening, not independent certification. Actual generated prose may still converge and must be clustered/reviewed.','independent_prose_count_established':False,'metric_is_semantic_proof':False})
internal=[]
for i in range(100):
 for j in range(i):internal.append({'card_a':cards[j]['id'],'card_b':cards[i]['id'],'score':round(similarity(700+i,700+j),6)})
internal=sorted(internal,key=lambda x:x['score'],reverse=True)[:30]
OUT.mkdir(exist_ok=False)
outputs={}
def write(name,rs):
 with (OUT/name).open('x',encoding='utf8',newline='\n') as f:
  for r in rs:f.write(canon(r)+'\n')
 outputs[name]=sha((OUT/name).read_bytes())
for n,r in [('cards.actual100.jsonl',cards),('jobs.body.jsonl',jobs),('job-input-hashes.actual100.jsonl',hashes),('old-neighbor-audit.actual100.jsonl',audit),('new-card-nearest-pairs.actual30.jsonl',internal),('pre-freeze-title-clarifications.actual2.jsonl',smallchanges)]:write(n,r)
target={1:{'记叙':12,'写人':8,'写景':8,'状物':6,'想象':4,'应用文':2},2:{'记叙':15,'写人':11,'写景':11,'状物':7,'想象':7,'应用文':2},3:{'记叙':19,'写人':13,'写景':12,'状物':9,'想象':10,'应用文':4},4:{'记叙':22,'写人':16,'写景':14,'状物':11,'想象':12,'应用文':5},5:{'记叙':22,'写人':16,'写景':14,'状物':11,'想象':12,'应用文':5},6:{'记叙':22,'写人':16,'写景':14,'状物':11,'想象':12,'应用文':5}}
assert [sum(target[g].values()) for g in range(1,7)]==[40,53,67,80,80,80]
report={'frozen_at':datetime.now().astimezone().isoformat(timespec='seconds'),'actual_authored_cards':100,'actual_jobs':100,'planned_total_cards':400,'remaining_300_cards_actually_authored':False,'planned400_grade_genre_counts':target,'first100_grade_counts':dict(Counter(c['grade'] for c in cards)),'first100_genre_counts':dict(Counter(c['genre'] for c in cards)),'first100_scope_counts':dict(Counter(c['artifact_scope'] for c in cards)),'planned_G4_G6_complete_work_scopes':240,'planned_G4_G6_narrative_descriptive_compositions':189,'planned_G4_G6_complete_fantasy':36,'planned_G4_G6_practical_documents':15,'high_grade_count_note':'240 includes225 composition/fantasy targets and15 practical documents; actual completed scope determined only after prose review, never grade reassignment','first100_G4_G6_complete_work_targets':60,'first100_G4_G6_narrative_descriptive_targets':48,'first100_G4_G6_fantasy_targets':9,'first100_G4_G6_practical_targets':3,'actual_generated_bodies':0,'qualified_independent_prose':0,'new_training_ready_works':0,'author_screened_old_card_count':700,'author_full_nearest_brief_reads':200,'independent_card_review_pass':False,'brief_characters':[min(len(c['content_brief']) for c in cards),max(len(c['content_brief']) for c in cards)],'output_caps':dict(Counter(j['max_new_tokens'] for j in jobs)),'input_sources':{str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in oldpaths+[source,policyfile,BASE/'cards.first100.authored.tsv',BASE/'initial-to-revised.actual10.jsonl']},'outputs':outputs,'whole_job_plain_contract_checks':100,'six_marker_hits':0,'heldout_name_hits':0,'gpu_calls':0,'training_performed':False,'deployment':False,'script_sha256':sha(Path(__file__).read_bytes())}
with (OUT/'manifest.json').open('x',encoding='utf8') as f:f.write(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:report[k] for k in ['actual_authored_cards','first100_grade_counts','first100_genre_counts','brief_characters','output_caps','outputs']},ensure_ascii=False,indent=2))
for a in audit:
 if int(a['source_card_id'][-4:]) in [19,45,49,50,53,66,68,69,73,79]:
  print('REVISED_NEIGHBORS',a['source_card_id'],a['title'],[(n['title'],n['content_brief']) for n in a['nearest_old_cards'][:2]])
print('TOP_INTERNAL_PAIRS',json.dumps(internal[:15],ensure_ascii=False))
