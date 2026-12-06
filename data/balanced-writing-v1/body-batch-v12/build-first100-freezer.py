import collections,hashlib,json,pathlib
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
S=lambda x:hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
rr=list(map(json.loads,(B/'801-900-neighbors.final-v3.actual100.jsonl').read_text(encoding='utf8').splitlines()))
reason={}
for f in ['801-900.bounded-revisions.actual24.jsonl','801-900.final-neighbor-revisions.actual3.jsonl','801-900.final-positive-briefs.actual7.jsonl']:
    for x in map(json.loads,(B/f).read_text(encoding='utf8').splitlines()):reason.setdefault(x['sequence'],[]).append(x['reason'])
risk={801:'与旧家庭手印共享印掌动作，本卡为班级集体认手印；实际正文若相同框架须合组。',807:'与旧午睡家庭卧室共享醒来帘光，本卡为集体活动室的同伴生活景，待实际全文比对。',809:'同香皂题材保留，本卡围绕大小变化的儿童提问，不凭题名改变证明独立。',813:'与旧夹豆腐同为取食学习，旧改用工具，本卡学习原工具的熟练感；最终结构仍待审。',824:'与旧合作画图不同，本游戏独画后分享差异；两轮示例必须计入约定次数。',828:'与旧借伞两次行动同有了解需要主题；苹果分给家人的目的与数量调整须正文自洽，不凭物名证明独立。',837:'旧木夹与新红夹同类物理结构，保留同题风险；本卡增加补夹手帕的观察，并未认证独立作品。',839:'旧蜗牛邮局为慢送邻居，本卡为协作接力完成快信目标；童话邮局同主题仍须正文合组。',849:'与旧奶奶小调同有祖孙转述，但实际事件为饭碗趣事的乡音表达，避免编真实方言词源。',856:'与旧球拍观察共有运动器材使用，乒乓拍与羽毛拍形态功能不同，但实际同体改写仍须合组。',869:'与旧展示设计草稿同有保留过程，实际为持续毛笔练字而非成品展示，保留主题风险。',872:'与本批游园会同有摊位广角，义卖是旧书问价转让，游园是游戏印章，正文若相同场面换物须合组。',894:'与义卖共享摊位场面，不以活动名不同证明独立；按实际游戏参与与歇息观察审文。',896:'与旧长跳绳共有器物，本卡个人短绳练习，正文应有不同使用动作，否则合组。',898:'与旧字典词请假同属字典幻想，实际目标为描述无名感受，不是词语请假后归位。',899:'与借耳朵同为限时交换幻想，本卡小城海风音乐会与影子归还；仅结构变体可能性待全文审。'}
notes=[]
for x in rr:
    seq=x['sequence'];notes.append(dict(sequence=seq,author='Codex /root/essay_scale AI source-card and question author',author_read_actual_card_and_final_top2_full_briefs=True,read_top2_ids=[n['id'] for n in x['nearest_cards'][:2]],read_top2_full_briefs=[n['content_brief'] for n in x['nearest_cards'][:2]],reason='；'.join(reason.get(seq,['全文读本卡及两张近邻，保留普通共有小学主题，不按检索分自动拒绝。']))+' '+risk.get(seq,'真实正文及全局情节合组仍待门，卡片不是独立作品证明。'),independent_review=False,qualified_independent_work=False))
(B/'801-900.author-full-neighbor-assessments.final.actual100.jsonl').open('x',encoding='utf8').write(''.join(C(x)+'\n' for x in notes))
import importlib.util
sp=importlib.util.spec_from_file_location('audit',B/'audit_first100-v2.py');a=importlib.util.module_from_spec(sp);sp.loader.exec_module(a)
pool=[];sources={}
for p in a.OLD_PATHS:
    rows=list(map(json.loads,p.read_text(encoding='utf8').splitlines()));pool+=rows;sources[str(p.relative_to(ROOT)).replace('\\','/')]=dict(rows=len(rows),sha256=S(p.read_bytes()))
identity=lambda x:x.get('id',x.get('source_card_id'))
brief=lambda x:x.get('brief',x.get('content_brief'))
assert len(pool)==len(set(map(identity,pool)))==1500
proof=dict(source_files=sources,actual_old_rows=len(pool),unique_ids=len(set(map(identity,pool))),unique_title_brief=len({(x['title'],brief(x)) for x in pool}),unique_briefs=len(set(map(brief,pool))),semantic_independence_established=False)
(B/'old-card-source-dedup.actual.json').open('x',encoding='utf8').write(json.dumps(proof,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
s=(B.parent/'body-batch-v11/freeze_second100.py').read_text(encoding='utf8')
s=s.replace('cards.701-800.revised-v1.tsv','cards.801-900.revised-final-v3.tsv').replace('701-800-neighbors.final-v1.actual100.jsonl','801-900-neighbors.final-v3.actual100.jsonl').replace('701-800.author-full-neighbor-assessments.final.actual100.jsonl','801-900.author-full-neighbor-assessments.final.actual100.jsonl')
s=s.replace('2:14,3:16','2:13,3:17').replace('enumerate(zip(rr,audit,notes),701)','enumerate(zip(rr,audit,notes),801)').replace('body-v11-card-','body-v12-card-').replace('body-v11-plain-','body-v12-plain-').replace('plan_version=11','plan_version=12')
start=s.index('QUESTION_FOCUS=');end=s.index('\nMARKERS=',start)
focus={814:'推荐放低篮子这个动作，谈自己的感受',815:'比较屋里与门外的两种需要和心情',827:'用已有行动说明怎样理解小鹿，也可以提出自己的不同选择',828:'比较两次行动和朋友说出的需要',829:'分清已经完成的准备与仍未知的聚会内容',844:'比较等待与赶来时的人物心情',845:'谈提笔时结束带来的期待和疑问，保留回信内容未知',846:'拟一个小题，用交换与提问解释理由',847:'推荐这次声音转变，谈留意反应与交流的联系',865:'谈自己更偏向哪种选择，也理解另一种心愿',866:'根据寻找与报喜的快慢动作想象节奏，谈心情变化',867:'比较两人的留意之处，保留是否得奖这一点未知',884:'联系一次适龄虚构经历，谈想念与新生活同时存在的心情',885:'推荐绕开小猫的动作，谈完成任务与留意别人心情的关系',886:'比较两次走路的行动与观察，谈陪伴带来的变化'}
s=s[:start]+'QUESTION_FOCUS='+repr(focus)+s[end:]
s=s.replace('；未给图样时先说明自创图上布局再举例','')
# Current two games require no unseen map. Future map games must opt in explicitly.
s=s.replace("assert '玩法介绍范例' in j['prompt']", "assert '未给图样时' not in j['prompt']\n            assert '玩法介绍范例' in j['prompt']")
s=s.replace("out=BASE/'701-800-frozen-v1'","out=BASE/'801-900-frozen-v1'")
start=s.index('    paths=[');end=s.index('\n    report=',start)
s=s[:start]+"    paths=[SOURCE,POLICY_PATH,FIRST/'cards.actual100.jsonl',FIRST/'jobs.body.jsonl',BASE/'cards.801-900.authored.tsv',BASE/'801-900.bounded-revisions.actual24.jsonl',BASE/'801-900.final-neighbor-revisions.actual3.jsonl',BASE/'801-900.final-positive-briefs.actual7.jsonl',BASE/'801-900-neighbors.initial.actual100.jsonl',BASE/'801-900-neighbors.final-v3.actual100.jsonl',BASE/'801-900.author-full-neighbor-assessments.final.actual100.jsonl',BASE/'old-card-source-dedup.actual.json',BASE/'audit_first100-v2.py',ROOT/'scripts/prepare_balanced_writing.py']"+s[end:]
s=s.replace('sequence_range=[701,800]','sequence_range=[801,900]').replace('old_card_count_indexed=1400','old_card_count_indexed=1500').replace('game_introduction_targets=3','game_introduction_targets=2')
s=s.replace('Coordinator reports v11 first100 actual EOS/25143 tokens and opened full review with local edits and isolation. These are construction observations, not global independent qualification or a teacher reliability rate. New contracts address observed synopsis and game ambiguity; no single-factor quality causal claim.','Coordinator reports v11 actual first100 EOS/25143 tokens and opened full review with edits/isolation. Card expansion continues in the existing6000/3000 objective; these observations are not a globally qualified rate. New inputs retain three modes, synopsis evidence and varied endings; layout instructions are absent from the current two games. No old raw or frozen scores changed.')
(B/'freeze_first100.py').open('x',encoding='utf8').write(s)
print('old actual',len(pool),'unique id',proof['unique_ids'],'titlebrief',proof['unique_title_brief'],'brief',proof['unique_briefs'])
