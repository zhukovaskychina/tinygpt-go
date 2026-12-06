import hashlib,importlib.util,json,pathlib,re
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
can=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
sha=lambda x:hashlib.sha256(x).hexdigest()
rows=lambda p:[json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
a=rows(B/'1301-1400-neighbors.final-v2.actual100.jsonl')
risk={1301:'同排队主题，本文上学前等他人数零钱的眼前观察，与替家人守队不同。',1306:'同豆角主题，本文厨房择两端与外婆交谈，旧文在菜地采收并提及后续择筋；实际成文须查框架。',1315:'同石板路主题，本文门廊固定视点细雨初湿，不据地名或季节差异直接认证独立。',1318:'与桥下流水同景物主题，本文桥上俯看草根碎石与柳枝，而旧文桥洞声响，需实际正文合组。',1320:'纸蛋托新近邻仍为实际旧卡具体事件，已替换为发箍外观与早晨佩戴，无需再全量重读旧正文。',1321:'与同类搪瓷生活物共享材质花纹，实际是盆洗毛巾、图案在水下晃，仍留普通状物框架风险。',1325:'与生日邀请同文书用途，本文看自画故事册且无编造具体年月日星期对应；只算候选文书，不作独立证明。',1334:'已替换第一张画保留这一具体重复故事；新梗概为递道具配角与主角偏好，保留与演小树旧文同舞台主题风险。',1343:'与雨后营地同场所，本文清晨洗漱折椅、帐篷渐开，不是雨后晾物再活动；须实际成文查结构。',1344:'与家乡傍晚篮球场同题材，本文等灯亮的固定站位光色，不凭地名改写认证独立。',1346:'与校园秋雨同主题，保留教室视点急缓雨势，最终实际正文有跨批同构风险。',1349:'改旧书签具体使用情节，改为给家中虚构小展览画实用指路卡并看远近效果；不是增加新父认证。',1353:'与云变化及雨点水面图画有共同幻想媒介，实际目标映出旧形状办短展，不作独立通过声明。',1358:'与玩笑分寸同主题，本文被模仿者自己表达边界，后续正常相处；角色方向与情节仍须正文审。',1362:'旧录问候后保留笑场实际剧情已替换，新为同步节日饭的实时介绍与听不清重说。',1366:'与同次活动两份记录共有留差异框架，保留实际正文合组风险，不把视角标签当新作品证据。',1367:'同敲门时结束的阅读结尾框架，故事为门外听画不敢入，非旅行归家；不凭人物换称呼证明独立。',1370:'同一阵雨不同视角已多次出现；新为室内两个窗口的笔记且雨持续未知，实际成文应留意跨批改写。',1374:'与看画平等交流、两种意见共同主题，本文一幅街景内各有观察焦点，非强行选择两版，待实际全文比对。',1377:'已替换教师未知植物查资料的旧剧情；新为动作猜词先猜洗脸、再看刷牙，不是新增知识事实。',1379:'与运动会散场共享场地，本文赛前器材旗帜逐渐聚拢，真实时间推进不同；仍需实际正文复核。',1387:'与旧妈妈围裙同物，本文孩子调好后参与摆碗、自取纸，保留状物使用框架风险。',1390:'与口袋同容物结构，本文彩边荷包的绳口褶皱与给家人看纸花，字面不同不认证作品独立。',1398:'文书为定时定地集合、各带一张自写卡，非借书归还，受众署名具体但不编班级年级身份。',1399:'回信明确暂定可参加时段、等回复后才确定；不是邀请方已商量好。',1400:'失物询问不是招领或已找到；蓝册署名是识别信息，不伪称管理员已收下。'}
notes=[]
for x in a:
 n=x['nearest_cards'][:2]
 notes.append(dict(sequence=x['sequence'],author='Codex /root/essay_scale AI card and question author',author_read_actual_card_and_final_top2_full_briefs=True,read_top2_ids=[v['id'] for v in n],read_top2_full_briefs=[v['content_brief'] for v in n],reason='实际读本卡及初检top2全文；修改后仅复读变化的新近邻，不重复全旧正文。'+risk.get(x['sequence'],'共同日常题材与相似分不是机械拒绝门；实际行动、观察层次与全文情节合组仍待真实成文审。'),independent_review=False,qualified_independent_work=False))
with (B/'1301-1400.author-full-neighbor-assessments.final.actual100.jsonl').open('x',encoding='utf8') as f:f.write(''.join(can(x)+'\n' for x in notes))
s=importlib.util.spec_from_file_location('auditor',B/'audit_second100.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
old=[];files={}
for p in m.OLD_PATHS:
 z=rows(p);old+=z;files[str(p.relative_to(ROOT)).replace('\\','/')]=dict(rows=len(z),sha256=sha(p.read_bytes()))
ids=[x.get('id',x.get('source_card_id')) for x in old];briefs=[x.get('content_brief',x.get('brief')) for x in old]
assert len(old)==len(set(ids))==2000
proof=dict(actual_old_rows=len(old),unique_ids=len(set(ids)),unique_title_and_brief=len(set((x['title'],b) for x,b in zip(old,briefs))),unique_briefs=len(set(briefs)),source_files=files,semantic_independence_established=False)
with (B/'old-card-source-dedup.second100.actual.json').open('x',encoding='utf8') as f:json.dump(proof,f,ensure_ascii=False,sort_keys=True,indent=2)
p=(B/'freeze_first100.py').read_text(encoding='utf8').replace('1201-1300','1301-1400').replace('body-v14-', 'body-v14-').replace('),1201):','),1301):').replace('sequence_range=[1201,1300]','sequence_range=[1301,1400]').replace('old_card_count_indexed=1900','old_card_count_indexed=2000').replace('actual15.jsonl','actual16.jsonl').replace('actual3.jsonl','actual1.jsonl').replace('old-card-source-dedup.first100','old-card-source-dedup.second100').replace('audit_first100.py','audit_second100.py').replace('1301-1400-neighbors.initial.actual100','1301-1400-neighbors.initial-v2.actual100')
focus={1307:'根据快跑与门前停留想象节奏，谈心情怎样变化',1308:'推荐添一只杯子的细节，说明它与等待朋友的关系',1309:'联系一次适龄虚构出门经历，谈停一下与继续走',1334:'说明为何注意递道具的配角，也可理解别人喜欢主角的选择',1335:'比较两次帮助前的话与行动，谈各自照顾到什么',1336:'为故事拟一个小题，用商量、停留与分开的行动解释',1367:'谈这个停住的结尾带来的感受，保留未给的室内后续',1368:'分清已画出的形状与尚未确定的去处，谈仍想问什么',1369:'理解给云命名与等待变化的两种观看，也可谈自己的选择',1370:'比较两个窗口所见与可能的心情，保留未给的雨持续时间'}
p=re.sub(r'QUESTION_FOCUS=\{.*?\}\n',lambda _: 'QUESTION_FOCUS='+repr(focus)+'\n',p,count=1)
with (B/'freeze_second100.py').open('x',encoding='utf8') as f:f.write(p)
v=(B/'verify-frozen-first100.py').read_text(encoding='utf8').replace('freeze_first100.py','freeze_second100.py').replace('1201-1300','1301-1400')
with (B/'verify-frozen-second100.py').open('x',encoding='utf8') as f:f.write(v)
print(json.dumps(proof,ensure_ascii=False))
