import hashlib,importlib.util,json,pathlib
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
S=lambda x:hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
rows=list(map(json.loads,(B/'1001-1100-neighbors.final-v1.actual100.jsonl').read_text(encoding='utf8').splitlines()))
edits={x['sequence']:x['reason'] for x in map(json.loads,(B/'1001-1100.bounded-revisions.actual29.jsonl').read_text(encoding='utf8').splitlines())}
risk={1003:'与旧踢毽练习同主题，本卡是偶然停在鞋面的一刻及同伴共看，实际若只重述练到成功须合组。',1004:'与旧没拍照出游同有听声观察，本卡主动停听并用文字记回，不是相机没电改观；保留风险待实际文。',1005:'与旧讲清楚活动同有表达调整，本为模型入口空间与弟弟视线，非时间顺序复述。',1015:'与旧同步做操共享大课间，现为三类活动各自节奏，实际若仅换动作须合组。',1019:'与旧书票和借书都有记录痕迹，新卡是自制借阅日期空格与填补，作品独立性待审。',1021:'与旧手套同物，观察补丁与叠放而非穿戴磨损；不以小细节变化认证独立作品。',1033:'与小镇吃面同旅途饭桌，本重点为一家人不同记忆对话；实际若同场改写须合组。',1035:'与旧初画保留同有不完美过程，本为主动暂停玩再继续，不能只凭纸冠替换画纸计独立。',1039:'与旧先问独处陪伴同有尊重需要，本为听明白拒绝游戏、约明天再问；保留角色模板风险。',1042:'与重新认识安静同学共有邀请发言主题，本为据画面发问的集体讨论，实际同框须合组。',1047:'与旧元宵灯谜同活动，具体观察散场而非沿路看灯猜谜，正常同题保留但不能只按时段算新作品。',1051:'风铃和旧铜铃同有声形，新卡细看铃舌的因果观察，实际若等同旧描述须合组。',1053:'与听脚步的操场同拟人听觉，目标是向新客人问候并道别，不是收集脚步节奏。',1061:'与旧接力同运动，本为赛后沿路走听各自紧张之处，实际不同记录待正文审。',1066:'与旧回听录音同素材，本为隔年声音比较并保存两版，不是刚录含糊纠音；保留题材聚类风险。',1071:'与不同画法共有审美交流，本为班刊标题空间用纸比位置，不凭换作品名判独立。',1073:'与老师承认紧张同坦诚主题，实际是比较写字速度的羡慕与听每人所重，可能收敛为理想老师模板，待全篇审。',1076:'与朋友记住爱好同留意别人话语，本为窗边空处与小鸟图的布置，保留同结构风险。',1081:'与山顶平台/山谷雾共享远眺，目标为云挡山与坡面影的停动联系，若成文套旧景须合组。',1083:'与春节清晨街口共享街景，实际为小聚后逐渐复常，不能仅凭时段改换认证独立。',1087:'与旧故事卡共用抽卡创作，现主要物体是木盒取放格，保留来自相同活动的情节风险。',1090:'与旧设计前稿都有版本，本为同册两版封面及装订实物，不靠派生版本数计新父。',1091:'与旧故事卡同自制卡，本卡按动物表情观察共同画作，实际若只是改卡名和收袋须合组。',1094:'与空信同无字内容，本目标为小巷识别旧石路图并回赠当下巷景，不是寄信人当面哼唱。',1095:'与日历留周末共愿望留存，本为书页山丘两季画图带走，幻想结构待全篇判断。',1097:'与旧把页留给小角色同有视角让渡，本为角色自己休息再选择继续，仍有同结构风险。'}
notes=[]
for x in rows:
    i=x['sequence'];notes.append(dict(sequence=i,author='Codex /root/essay_scale AI source-card and final-question author',author_read_actual_card_and_final_top2_full_briefs=True,read_top2_ids=[v['id'] for v in x['nearest_cards'][:2]],read_top2_full_briefs=[v['content_brief'] for v in x['nearest_cards'][:2]],reason=edits.get(i,'全文读新卡和两张实际近邻，普通小学共同主题不依检索分机械拒绝。')+' '+risk.get(i,'独立作品需实际全文语义与情节合组，源卡和词面唯一不是通过证据。'),independent_review=False,qualified_independent_work=False))
(B/'1001-1100.author-full-neighbor-assessments.final.actual100.jsonl').open('x',encoding='utf8').write(''.join(C(x)+'\n' for x in notes))
sp=importlib.util.spec_from_file_location('aud',B/'audit_first100.py');a=importlib.util.module_from_spec(sp);sp.loader.exec_module(a)
pool=[];sources={}
for p in a.OLD_PATHS:
    q=list(map(json.loads,p.read_text(encoding='utf8').splitlines()));pool+=q;sources[str(p.relative_to(ROOT)).replace('\\','/')]=dict(rows=len(q),sha256=S(p.read_bytes()))
brief=lambda x:x.get('brief',x.get('content_brief'));ident=lambda x:x.get('id',x.get('source_card_id'))
assert len(pool)==len(set(map(ident,pool)))==1700
proof=dict(source_files=sources,actual_old_rows=len(pool),unique_ids=len(set(map(ident,pool))),unique_title_brief=len({(x['title'],brief(x)) for x in pool}),unique_briefs=len(set(map(brief,pool))),semantic_independence_established=False)
(B/'old-card-source-dedup.actual.json').open('x',encoding='utf8').write(json.dumps(proof,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
s=(B.parent/'body-batch-v12/freeze_first100.py').read_text(encoding='utf8')
s=s.replace('cards.801-900.revised-final-v3.tsv','cards.1001-1100.revised-v1.tsv').replace('801-900-neighbors.final-v3.actual100.jsonl','1001-1100-neighbors.final-v1.actual100.jsonl').replace('801-900.author-full-neighbor-assessments.final.actual100.jsonl','1001-1100.author-full-neighbor-assessments.final.actual100.jsonl')
s=s.replace('{1:10,2:13,3:17,4:20,5:20,6:20}','{4:25,5:30,6:45}').replace("==15\n    cards,jobs", "==10\n    cards,jobs").replace('enumerate(zip(rr,audit,notes),801)','enumerate(zip(rr,audit,notes),1001)').replace('body-v12-card-','body-v13-card-').replace('body-v12-plain-','body-v13-plain-').replace('plan_version=12','plan_version=13')
s=s.replace("        if subtype=='game_introduction':\n            c['actual_teaching_target']", "        if reflection:\n            c['actual_teaching_target']='原创故事梗概阅读感受表达（非全文阅读理解）'\n        if subtype=='game_introduction':\n            c['actual_teaching_target']")
start=s.index('QUESTION_FOCUS=');end=s.index('\nMARKERS=',start)
focus={1007:'推荐包铃这个准备动作，谈自己的感受',1008:'理解爱惜彩铅的心情，也谈自己会怎样使用',1009:'比较练习与阅读各自的需要',1034:'分清看见的线索和自己的猜想',1035:'联系一次适龄虚构尝试，谈暂停与继续怎样并存',1036:'谈相互点头之后的可能性，保留最终画法未知',1067:'比较两次入教室的行动及可能的心情',1068:'谈自己可能怎样选，也理解送出与保留的心情',1069:'拟一个小题，用赶路、返回与再出发解释理由',1070:'并读两种留意之处，保留目的地未知，谈各自的生活位置'}
s=s[:start]+'QUESTION_FOCUS='+repr(focus)+s[end:]
# No game is planned in these100. Reuse one traceable unchanged old game only in CPU negative controls.
fixture="CONTROL_GAME_SOURCE=ROOT/'data/balanced-writing-v1/body-batch-v12/801-900-frozen-v1/jobs.body.jsonl'\nCONTROL_GAME_JOB=next(j for j in ROWS(CONTROL_GAME_SOURCE) if j['metadata']['writing_subtype']=='game_introduction')\n"
at=s.index('MARKERS=');s=s[:at]+fixture+s[at:]
s=s.replace("next(j for j in jobs if j['metadata']['writing_subtype']=='game_introduction')",'CONTROL_GAME_JOB')
s=s.replace("out=BASE/'801-900-frozen-v1'","out=BASE/'1001-1100-frozen-v1'")
start=s.index('    paths=[');end=s.index('\n    report=',start)
s=s[:start]+"    paths=[SOURCE,POLICY_PATH,FIRST/'cards.actual100.jsonl',FIRST/'jobs.body.jsonl',CONTROL_GAME_SOURCE,BASE/'cards.1001-1100.authored.tsv',BASE/'1001-1100.bounded-revisions.actual29.jsonl',BASE/'1001-1100-neighbors.initial.actual100.jsonl',BASE/'1001-1100-neighbors.final-v1.actual100.jsonl',BASE/'1001-1100.author-full-neighbor-assessments.final.actual100.jsonl',BASE/'old-card-source-dedup.actual.json',BASE/'audit_first100.py',ROOT/'scripts/prepare_balanced_writing.py']"+s[end:]
s=s.replace('sequence_range=[801,900]','sequence_range=[1001,1100]').replace('old_card_count_indexed=1500','old_card_count_indexed=1700').replace('reading_reflection_targets=15','reading_reflection_targets=10').replace('game_introduction_targets=2','game_introduction_targets=0')
s=s.replace('Coordinator reports v11 actual first100 EOS/25143 tokens and opened full review with edits/isolation. Card expansion continues in the existing6000/3000 objective; these observations are not a globally qualified rate. New inputs retain three modes, synopsis evidence and varied endings; layout instructions are absent from the current two games. No old raw or frozen scores changed.','Coordinator reports unified3209 parents, grades4/5/6=513/477/283 and declared complete new high-grade856, with old1939 format-only retention not semantic certification. New allocation changes only future writing-internal grade coverage to50/60/90 per200, not essay20percent or student training. These100 are cards, not globally qualifying prose.')
(B/'freeze_first100.py').open('x',encoding='utf8').write(s)
v=(B.parent/'body-batch-v12/verify-frozen-first100.py').read_text(encoding='utf8').replace('801-900-frozen-v1','1001-1100-frozen-v1').replace('801-900-frozen-verification.actual.json','1001-1100-frozen-verification.actual.json').replace("next(j for j in jobs if j['metadata']['writing_subtype']=='game_introduction')",'f.CONTROL_GAME_JOB')
(B/'verify-frozen-first100.py').open('x',encoding='utf8').write(v)
print('indexed',len(pool),proof['unique_ids'],proof['unique_title_brief'],proof['unique_briefs'])
