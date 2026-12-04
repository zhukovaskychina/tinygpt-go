import collections,hashlib,json,pathlib,re
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
can=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
sha=lambda x:hashlib.sha256(x).hexdigest()
r=lambda p:[json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
audit=r(B/'1201-1300-neighbors.final-v2.actual100.jsonl')
risk={1211:'同为亲子散步，实际目标为分辨声源，不是模仿鸟叫或看画。',1227:'同为家乡话，实际为同伴双方互教招呼，不是长辈单向教后打电话展示；仍需实际正文合组。',1234:'与未知来历/未交代结尾同阅读目标，故事是纸船漂流观察，不把教学目标相同视为独立证明。',1255:'与归还说明同文种，明确两块已还、一块经同意续借待还，非换数全部归还。',1256:'与为缺席同伴保留材料存在同框架风险，实际正文需跨批情节合组。',1264:'同家庭模仿游戏主题，本文模仿声音再谈留意；共同框架风险保留，不宣称新作品成立。',1267:'同第二次改变记录行动目标，本文叶片保存与画下后留在草边；实际正文继续查同框架。',1276:'同记住家人食物习惯，本文买早点分食而非出游分装点心；相近照料框架留后续实际正文合组。',1287:'整理材料盒与旧资料盒共享功能主题，不能只凭容器细节宣称独立。',1289:'与标志筒共享体育路线主题，物形不同不等于作品独立；须实际正文查情节。',1298:'同进度说明，本文全部交齐并等待查看，与尚未补齐或分批归还的事实状态不同。',1299:'本文是待回复后才安排的到访询问，不是已确认到访。',1300:'本文是物主同意未来借出、课后交付，非借方已归还；人物方向和完成状态待正文审。'}
notes=[]
for a in audit:
 n=a['nearest_cards'][:2]
 reason='已读实际本卡及初检top2全文，并只复读实际变化的最终近邻。正常同主题不按检索分数自动拒绝；'+risk.get(a['sequence'],'保留本卡具体行动或观察顺序，实际正文与全局情节合组尚未通过，卡身份或字面唯一不能证明独立作品。')
 notes.append(dict(sequence=a['sequence'],author='Codex /root/essay_scale AI source-card and final-question author',author_read_actual_card_and_final_top2_full_briefs=True,read_top2_ids=[x['id'] for x in n],read_top2_full_briefs=[x['content_brief'] for x in n],reason=reason,independent_review=False,qualified_independent_work=False))
with (B/'1201-1300.author-full-neighbor-assessments.final.actual100.jsonl').open('x',encoding='utf8') as f:f.write(''.join(can(x)+'\n' for x in notes))
spec={};old=[]
for a in audit:
 for n in a['nearest_cards']:
  if n['pool']=='old1900':spec[n['source_file']]=n['source_file_sha256']
# Do not infer pool size from the retrieved subset: read all eight owning files.
paths=['body-batch-v5/frozen/cards.frozen.jsonl','body-batch-v7/cards.actual200.jsonl','body-batch-v8/cards.actual200.jsonl','body-batch-v9/cards400-registry-v1/registry.actual400.jsonl','body-batch-v10/cards200-registry-v1/registry.actual200.jsonl','body-batch-v11/cards200-registry-v1/registry.actual200.jsonl','body-batch-v12/cards200-registry-v1/registry.actual200.jsonl','body-batch-v13/cards200-registry-v1/registry.actual200.jsonl']
files={}
for rel in paths:
 p=B.parent/rel;z=r(p);s=sha(p.read_bytes());key=str(p.relative_to(ROOT)).replace('\\','/')
 if key in spec:assert s==spec[key]
 old+=z;files[key]=dict(rows=len(z),sha256=s)
ids=[x.get('id',x.get('source_card_id')) for x in old];briefs=[x.get('content_brief',x.get('brief')) for x in old]
assert len(old)==len(set(ids))==1900
proof=dict(actual_old_rows=len(old),unique_ids=len(set(ids)),unique_title_and_brief=len(set((x['title'],b) for x,b in zip(old,briefs))),unique_briefs=len(set(briefs)),source_files=files,semantic_independence_established=False)
with (B/'old-card-source-dedup.first100.actual.json').open('x',encoding='utf8') as f:json.dump(proof,f,ensure_ascii=False,sort_keys=True,indent=2)
p=(B.parent/'body-batch-v13/freeze_second100.py').read_text(encoding='utf8')
p=p.replace('1101-1200','1201-1300').replace('cards.1201-1300.revised-v1.tsv','cards.1201-1300.revised-v2.tsv').replace('1201-1300-neighbors.final-v1','1201-1300-neighbors.final-v2').replace('actual36.jsonl','actual15.jsonl').replace('old-card-source-dedup.second100','old-card-source-dedup.first100').replace('audit_second100.py','audit_first100.py').replace('body-v13-','body-v14-').replace('plan_version=13','plan_version=14').replace('],1101)','],1201)').replace('sequence_range=[1101,1200]','sequence_range=[1201,1300]').replace('old_card_count_indexed=1800','old_card_count_indexed=1900')
p=p.replace("BASE/'1201-1300.bounded-revisions.actual15.jsonl',", "BASE/'1201-1300.bounded-revisions.actual15.jsonl',BASE/'1201-1300.followup-revisions.actual3.jsonl',BASE/'1201-1300-neighbors.final-v1.actual100.jsonl',")
focus={1207:'推荐先找页码再递书的小动作，说明为什么打动自己',1208:'比较面湖与面草地各自所见，谈交换位置后的发现',1209:'理解收藏的心情，也可谈自己会怎样挑选',1234:'区分眼前船的行动与来历猜想，保留未交代的事情',1235:'把弯桥带来的新想法联系一次适龄虚构创作经历',1236:'谈这个结尾留下的期待，分清今天已发生与下次计划',1267:'比较两次留下叶片记忆的行动与结果',1268:'理解写满与为未来留白，也可谈自己的安排',1269:'拟一个小题，用摆椅、写问与共同翻书解释理由',1270:'比较两本日记的不同留意，保留下一次归期未知'}
p=re.sub(r'QUESTION_FOCUS=\{.*?\}\n',lambda m:'QUESTION_FOCUS='+repr(focus)+'\n',p,count=1)
p=p.replace('Coordinator reports unified3209 parents, grades4/5/6=513/477/283 and declared complete new high-grade856, with old1939 format-only retention not semantic certification.', 'Coordinator currently reports mechanical3392 source parents and961 high-grade declared-complete scopes, not global independence certification; remaining targets2608 parents and2039 high scopes. Old1939 format-only retention is not semantic completeness certification.')
with (B/'freeze_first100.py').open('x',encoding='utf8') as f:f.write(p)
v=(B.parent/'body-batch-v13/verify-frozen-second100.py').read_text(encoding='utf8').replace('freeze_second100.py','freeze_first100.py').replace('1101-1200','1201-1300')
with (B/'verify-frozen-first100.py').open('x',encoding='utf8') as f:f.write(v)
print(json.dumps(proof,ensure_ascii=False))
