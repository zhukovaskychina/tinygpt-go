import hashlib,importlib.util,json,pathlib
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
S=lambda x:hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
r=list(map(json.loads,(B/'1101-1200-neighbors.final-v1.actual100.jsonl').read_text(encoding='utf8').splitlines()))
edit={x['sequence']:x['reason'] for x in map(json.loads,(B/'1101-1200.bounded-revisions.actual36.jsonl').read_text(encoding='utf8').splitlines())}
risk={1101:'与旧给饭香起名同感官想象，本为用线再添碗、家人各画的视觉游戏，不凭换表达媒介证明独立。',1108:'与借伞先问共有照顾需要主题，本为同撑伞时观察肩湿并征求移伞，不是又一次借伞改写的认证。',1109:'与画满画册共有整齐与个人选择，实际做同图感谢卡的重复劳动是否独立须全文看。',1116:'与旧雨后山路共享环境，本聚焦蛛网水滴近景与远坡，不以小焦点新增自动认证一件作品。',1119:'与旧笔袋同收纳，布卷插袋系带的结构和写生用途不同，实际套写仍须合组。',1121:'与旧粉笔同物，新为补画班级标记的短白笔，别仅按用途语句重写计独立。',1124:'与折声纸船共享装载声音的幻想，实际纸鹤送风讲树叶后送回原树；新结构是否独立待正文。',1126:'与旧换座位同主题，本为家庭按聊天选座，非给长辈稳椅或课堂看纸图；保留风险。',1128:'同图故事是自画虚构情景的文字讲述，不是学生模型看图能力证明。',1133:'与旧手工不完美共享保留痕迹，本为压皱小册后沿痕画路，不抹去损伤；待全篇合组。',1135:'与旧等待后笑同有节奏感，本为台前开口怪兽声，保留表演题材风险，不伪称原文短句。',1139:'与旧爸爸倾听争执同素材，本为听到后半才改口的具体时序，不能仅按亲属改变认独立。',1145:'新归栏鸭群不同于修鞋摊静景，明确路口、院门与晚饭远声的移动关系。',1148:'与文具使用观察同大类，小笔架横放毛笔是特定作用，不由题名证明成文独立。',1149:'小白板与旧白板同物，新为已办家庭留言更新和添小猫，实际如套旧说明须合组。',1150:'与学交接棒共享练习，新的主要物体描写如果实际只重写旧交棒课，必须合组，未自批。',1151:'与纸眼镜同装扮道具，面具蓝云与不对称眼孔待实际观察文区别，不凭换物证明独立。',1154:'与软城墙同积木幻想，现为画纸天空和敲桌雨声的小人雨天体验，结构风险留待全文。',1159:'与旧笑话没说成同家庭讲述，本为主动放慢人物反应而非别人转话题，留题材风险。',1163:'与旧出游文字/图片记录同大类，本为旅途几处普通对话，实际若模板改写须合组。',1164:'与旧家庭旧事共回忆，本为家人区分猜想和现场已知经过，不能将猜想当真实童年动机。',1165:'与不同画法共保留意见主题，本为故事稿旁争议并朗读两版，保留同结构风险。',1166:'与同事两页/两种结尾共创作版本主题，本为同一作者换开头找旅途招呼，实际正文合组待门。',1167:'与旧两次行动同阅读关注，关灯时先看场景与再询问是本梗概具体行动，不伪推屋内人实际已离开。',1169:'与两份观察记录同阅读框架，种植时泥苗与递水笑的视角只是素材，不能据槽位认新独立作品。',1174:'普通审美权衡主题保留，隔天再回应与现场马上取舍不同，实际文章仍可能同框。',1176:'与成年人未熟练主题共性，本为老师街景画与未顺车轮，不称获奖或专业。',1179:'新跳皮筋不同于雨后跑道场景；与大课间运动共享空间，实际描写若仅换运动名须合组。',1182:'与夏夜小院同闲坐主题，树下邻里交流的真实文字待正文，不能靠场地改称独立。',1188:'物件从旧改用容器替为纱网罩，提开前后看见与遮盖关系不同，仍需实际文证独立。',1193:'已换旧互寄海声的框架，新小竹借行走小路亲自到池塘归来；所有能力明示童话。',1196:'与小巷收信同地景记忆，新桥主动捎问候后听回应而非识无字信寄信人，保留结构风险。',1197:'与配角休息页同元故事世界，新为人物走向末页新门的选择；实际若只是相同作者协商模板须合组。'}
notes=[dict(sequence=x['sequence'],author='Codex /root/essay_scale AI source-card and final-question author',author_read_actual_card_and_final_top2_full_briefs=True,read_top2_ids=[v['id'] for v in x['nearest_cards'][:2]],read_top2_full_briefs=[v['content_brief'] for v in x['nearest_cards'][:2]],reason=edit.get(x['sequence'],'全文读本卡和初检top2；正常共同主题不按相似分机械拒绝。')+' '+risk.get(x['sequence'],'实际全文与全局情节合组未过，卡和字面唯一不是独立作品通过证据。'),independent_review=False,qualified_independent_work=False) for x in r]
(B/'1101-1200.author-full-neighbor-assessments.final.actual100.jsonl').open('x',encoding='utf8').write(''.join(C(x)+'\n' for x in notes))
sp=importlib.util.spec_from_file_location('aud',B/'audit_second100.py');a=importlib.util.module_from_spec(sp);sp.loader.exec_module(a)
pool=[];src={}
for p in a.OLD_PATHS:
    q=list(map(json.loads,p.read_text(encoding='utf8').splitlines()));pool+=q;src[str(p.relative_to(ROOT)).replace('\\','/')]=dict(rows=len(q),sha256=S(p.read_bytes()))
ident=lambda x:x.get('id',x.get('source_card_id'));brief=lambda x:x.get('brief',x.get('content_brief'))
assert len(pool)==len(set(map(ident,pool)))==1800
proof=dict(source_files=src,actual_old_rows=len(pool),unique_ids=len(set(map(ident,pool))),unique_title_brief=len({(x['title'],brief(x)) for x in pool}),unique_briefs=len(set(map(brief,pool))),semantic_independence_established=False)
(B/'old-card-source-dedup.second100.actual.json').open('x',encoding='utf8').write(json.dumps(proof,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
s=(B/'freeze_first100.py').read_text(encoding='utf8').replace('cards.1001-1100.revised-v1.tsv','cards.1101-1200.revised-v1.tsv').replace('1001-1100-neighbors.final-v1.actual100.jsonl','1101-1200-neighbors.final-v1.actual100.jsonl').replace('1001-1100.author-full-neighbor-assessments.final.actual100.jsonl','1101-1200.author-full-neighbor-assessments.final.actual100.jsonl').replace('enumerate(zip(rr,audit,notes),1001)','enumerate(zip(rr,audit,notes),1101)')
s=s.replace("APPLICATION_SYSTEM=next(j['system'] for j in FIRST_JOBS if j['metadata']['genre']=='应用文')","APPLICATION_SYSTEM=next(j['system'] for j in FIRST_JOBS if j['metadata']['genre']=='应用文')+'读者年级只决定措辞，作者身份按题设署名；日期只写给定部分。'")
s=s.replace("assert '署名' in j['prompt']", "assert '读者年级只决定措辞' in j['system'] and '日期只写给定部分' in j['system']\n        assert '把读者年级当作作者年级' not in both\n        assert '署名' in j['prompt']")
s=s.replace('供小学{grade}年级阅读学习','供小学{grade}年级读者阅读的虚构范例').replace('direct_application_document_v4','direct_application_document_v5_reader_author_separated')
start=s.index('QUESTION_FOCUS=');end=s.index('\nCONTROL_GAME_SOURCE=',start)
focus={1107:'根据搬凳子和等待的行动想象节奏，谈自己的心情变化',1108:'推荐先问再移伞的动作，谈关心与对方感受',1109:'理解整齐感谢卡的选择，也可谈自己会怎样做',1134:'拟一个小题，用送出、还来和排碗解释理由',1135:'根据停看与开口的行动想象节奏，谈等待和惊喜',1136:'分清已寄出与对回应的猜想，保留没有给定的后续',1167:'比较两次关灯的行动与已知处境',1168:'谈自己可能怎样安排，也理解倾听与一起玩的吸引',1169:'比较两种留意与心情，保留后续生长未知',1170:'推荐重新商量署名顺序的行动，谈贡献怎样被看见'}
s=s[:start]+'QUESTION_FOCUS='+repr(focus)+s[end:]
s=s.replace("out=BASE/'1001-1100-frozen-v1'","out=BASE/'1101-1200-frozen-v1'")
start=s.index('    paths=[');end=s.index('\n    report=',start)
s=s[:start]+"    paths=[SOURCE,POLICY_PATH,FIRST/'cards.actual100.jsonl',FIRST/'jobs.body.jsonl',CONTROL_GAME_SOURCE,BASE/'cards.1101-1200.authored.tsv',BASE/'1101-1200.bounded-revisions.actual36.jsonl',BASE/'1101-1200-neighbors.initial.actual100.jsonl',BASE/'1101-1200-neighbors.final-v1.actual100.jsonl',BASE/'1101-1200.author-full-neighbor-assessments.final.actual100.jsonl',BASE/'old-card-source-dedup.second100.actual.json',BASE/'audit_second100.py',ROOT/'scripts/prepare_balanced_writing.py']"+s[end:]
s=s.replace('sequence_range=[1001,1100]','sequence_range=[1101,1200]').replace('old_card_count_indexed=1700','old_card_count_indexed=1800')
(B/'freeze_second100.py').open('x',encoding='utf8').write(s)
v=(B/'verify-frozen-first100.py').read_text(encoding='utf8').replace('freeze_first100.py','freeze_second100.py').replace('1001-1100-frozen-v1','1101-1200-frozen-v1').replace('1001-1100-frozen-verification.actual.json','1101-1200-frozen-verification.actual.json')
at=v.index('summary=dict(')
v=v[:at]+"b=copy.deepcopy(next(j for j in jobs if j['metadata']['genre']=='应用文'));b['prompt']+='把读者年级当作作者年级写入文书。';rejected('reader_grade_as_author_grade',b)\n"+v[at:]
(B/'verify-frozen-second100.py').open('x',encoding='utf8').write(v)
print('actual indexed',len(pool),proof['unique_ids'],proof['unique_title_brief'],proof['unique_briefs'])
