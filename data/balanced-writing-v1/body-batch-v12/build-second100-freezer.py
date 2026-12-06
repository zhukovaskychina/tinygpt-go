import importlib.util,hashlib,json,pathlib
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
S=lambda x:hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
r=list(map(json.loads,(B/'901-1000-neighbors.final-v1.actual100.jsonl').read_text(encoding='utf8').splitlines()))
edits={x['sequence']:x['reason'] for x in map(json.loads,(B/'901-1000.bounded-revisions.actual26.jsonl').read_text(encoding='utf8').splitlines())}
risks={903:'与叶子扮船共同点为假装出游，本为同伴扮船长乘客及地垫场景，童趣题材保留风险，实际成文合组待审。',915:'与果篮分享同有招待题材，动作目标是摆叶与等待邀请，非换高低满足身高；不得仅凭动物改变计独立。',916:'与雪天窗内外同为天气需要比较，本为晒被与水洼的相反愿望，实际全文若同框改写须合组。',925:'与旧三人接画共同创造故事，本为双人口头人物行动与结尾、交换先后；规则和成文独立性待审。',929:'与前稿保留主题相似，本读感材料为初学家画留下歪墙，不能凭文种改变计新作品独立性。',935:'与旧田野劳动景共有收工空篮，保留收后田茬与春耕/草堆场面差异，实际景物描写若套写须合组。',942:'与先画圆共享双人绘画，本为互补动物前后半的相互接续，一人一张各补一次，不能额外算回合。',952:'与校园义卖共享摊位，实际为互换内容介绍而非定价购买，仍有同体场面风险，不按活动名认证独立。',955:'地球仪形状功能必然与旧物描述共有，本卡增加旁边愿望卡及小船小山想象，不当独立作品证明。',959:'与收掌声口袋共享保存声音的幻想，目标为晚安送回窗边而非取舍掌声；完整幻想结构仍待成文判断。',962:'与带爷爷参观开放日相似，目标为向家人介绍原创故事时自己的紧张交流，不是带路过程，保留风险。',964:'与不同暑假愿望同一阅读关注，本为同一绘画目标两条观察路线；若实际只是远行/留家改写则合组。',971:'不再沿用前稿展示的情节，明确班会迟疑、听别人到发现当下开心的时序。',975:'与旧观察本/草稿本共享笔记物，本为课堂未知到补说明的使用，实际全文合组未通过。',982:'与旧功劳分清共享贡献主题，本为组员各说自己再发现未见准备、共同写后记；保留源情节接近风险。',986:'两次行动是积木收尾记录，已替换旧递画求赞的具体情节；比较行动这一教学框架仍共用。',988:'与妈妈学拍掌同为成人学习，具体交换画动物后半并添尾巴，不凭换亲属名认独立。',991:'与校园交流日同校园空间，本为纸偶讲故事、连环画、分组朗读同时开展，实际景物若套旧场面须合组。',996:'收音机与录音机不同用途，本为旧磁带合唱熟悉笑声，仍与旧家庭录音共享素材；实际正文须区分播放与收听广播。',997:'与旧树留回忆共树叶载信息，本为保留争论后观察补画，不仅改提问内容；实际全篇待合组。',999:'已替换旧日历留一天框架，现为小河练朗读；与逗号旁的风同有标点幻想但角色目标、动作与收束不同。'}
notes=[]
for x in r:
    seq=x['sequence'];notes.append(dict(sequence=seq,author='Codex /root/essay_scale AI source-card and question author',author_read_actual_card_and_final_top2_full_briefs=True,read_top2_ids=[n['id'] for n in x['nearest_cards'][:2]],read_top2_full_briefs=[n['content_brief'] for n in x['nearest_cards'][:2]],reason=edits.get(seq,'全文读本卡与top2，保留共有正常小学主题，不以检索分当重复的自动裁决。')+' '+risks.get(seq,'独立性仅在实际全文合组后判定，源卡与词面唯一不足以证明独立作品。'),independent_review=False,qualified_independent_work=False))
(B/'901-1000.author-full-neighbor-assessments.final.actual100.jsonl').open('x',encoding='utf8').write(''.join(C(x)+'\n' for x in notes))
sp=importlib.util.spec_from_file_location('aud',B/'audit_second100.py');a=importlib.util.module_from_spec(sp);sp.loader.exec_module(a)
pool=[];sources={}
for p in a.OLD_PATHS:
    q=list(map(json.loads,p.read_text(encoding='utf8').splitlines()));pool+=q;sources[str(p.relative_to(ROOT)).replace('\\','/')]=dict(rows=len(q),sha256=S(p.read_bytes()))
brief=lambda x:x.get('brief',x.get('content_brief'));identity=lambda x:x.get('id',x.get('source_card_id'))
assert len(pool)==len(set(map(identity,pool)))==1600
proof=dict(source_files=sources,actual_old_rows=len(pool),unique_ids=len(set(map(identity,pool))),unique_title_brief=len({(x['title'],brief(x)) for x in pool}),unique_briefs=len(set(map(brief,pool))),semantic_independence_established=False)
(B/'old-card-source-dedup.second100.actual.json').open('x',encoding='utf8').write(json.dumps(proof,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
s=(B/'freeze_first100.py').read_text(encoding='utf8').replace('cards.801-900.revised-final-v3.tsv','cards.901-1000.revised-v1.tsv').replace('801-900-neighbors.final-v3.actual100.jsonl','901-1000-neighbors.final-v1.actual100.jsonl').replace('801-900.author-full-neighbor-assessments.final.actual100.jsonl','901-1000.author-full-neighbor-assessments.final.actual100.jsonl').replace('2:13,3:17','2:14,3:16').replace('enumerate(zip(rr,audit,notes),801)','enumerate(zip(rr,audit,notes),901)')
start=s.index('QUESTION_FOCUS=');end=s.index('\nMARKERS=',start)
focus={915:'推荐铺叶摆果子的准备动作，谈自己的感受',916:'比较晒被与盼水洼的两种愿望',928:'分清盒外线索和仍未知的盒内东西',929:'联系一次适龄虚构尝试，谈留下不熟练记录的感受',945:'推荐放鞋这个动作，谈期待怎样通过准备显出来',946:'比较两次告别行动，谈自己的理解',947:'理解人物想画满的心情，也可谈自己会怎样留空间',964:'谈自己更偏向哪条观察路线，也理解另一种收获',965:'谈照看到花苞带来的期待，保留花色样子未知',966:'拟一个小题，用盒子两次使用的行动解释理由',967:'根据等待与笑的动作想象节奏，谈紧张放松的转变',983:'比较两人的留意与心情，保留重逢时间未知',984:'联系一次适龄虚构告别，谈短暂停留为何被记住',985:'推荐保留问号的动作，谈认真与暂不知道怎样并存',986:'比较两次收起积木城的动作与记录，谈自己的感受'}
s=s[:start]+'QUESTION_FOCUS='+repr(focus)+s[end:]
s=s.replace("out=BASE/'801-900-frozen-v1'","out=BASE/'901-1000-frozen-v1'")
start=s.index('    paths=[');end=s.index('\n    report=',start)
s=s[:start]+"    paths=[SOURCE,POLICY_PATH,FIRST/'cards.actual100.jsonl',FIRST/'jobs.body.jsonl',BASE/'cards.901-1000.authored.tsv',BASE/'901-1000.bounded-revisions.actual26.jsonl',BASE/'901-1000-neighbors.initial.actual100.jsonl',BASE/'901-1000-neighbors.final-v1.actual100.jsonl',BASE/'901-1000.author-full-neighbor-assessments.final.actual100.jsonl',BASE/'old-card-source-dedup.second100.actual.json',BASE/'audit_second100.py',ROOT/'scripts/prepare_balanced_writing.py']"+s[end:]
s=s.replace('sequence_range=[801,900]','sequence_range=[901,1000]').replace('old_card_count_indexed=1500','old_card_count_indexed=1600')
(B/'freeze_second100.py').open('x',encoding='utf8').write(s)
v=(B/'verify-frozen-first100.py').read_text(encoding='utf8').replace('freeze_first100.py','freeze_second100.py').replace('801-900-frozen-v1','901-1000-frozen-v1').replace('801-900-frozen-verification.actual.json','901-1000-frozen-verification.actual.json')
(B/'verify-frozen-second100.py').open('x',encoding='utf8').write(v)
print('actual indexed',len(pool),proof['unique_title_brief'],proof['unique_briefs'])
