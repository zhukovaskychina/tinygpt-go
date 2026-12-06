import hashlib,importlib.util,json,pathlib,re
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
can=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
sha=lambda x:hashlib.sha256(x).hexdigest()
rows=lambda p:[json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
a=rows(B/'1501-1600-neighbors.final-v2.actual100.jsonl')
risk={1501:'同记问题待解释的学习主题，本文纸角问题回看后缩小疑点，不凭场景换教师认证独立。',1503:'已替换临时保管物件后归还的旧剧情，新为双方各画与共盘观察，不争私人持有。',1504:'同新搭档配合主题，实际先喊名轻传再互商远近，不是单方示范追赶熟练者。',1507:'椅子邀请与旧移椅让人被看见同善意小动作主题，实际共读新成员入座而非讨论发言，仍留同框架风险。',1509:'同贝壳珍惜主题，本文各持一枚而存放时间不同，非一人全收导致摆不开。',1529:'已替换等待观摩再轮到自己的模板，新为自己摆弄拍听漏、放下请重说再练。',1533:'已替换旅行累后改慢走的旧情节，新为大人判断道路错后问路回原路，不扩实际地图知识。',1534:'同递两次物件目标，实际改交接时机而非改苹果数量；注意手中物放稳才交付的状态。',1535:'同未续故事结尾，实际两人轮讲记住最后一句并约续，不冒充已完成桥下情节。',1536:'与围巾转半圈/先翻书页共享照顾观看的目标，实际对面图中文字方向不同，实际正文合组待门。',1537:'已替换跳舞得意时讲动作的具体旧剧情，新为封面里为我添角色、藏着揭晓的神态。',1540:'已替换爸爸听争执后修改猜测，新为自己讲糊涂事先笑，非再做原争执版本。',1544:'已替换泳馆外等候同场景，新为雨后车棚的遮露干湿，仍与树荫停车棚同题材。',1549:'与指路卡同展览卡片，本文作品题名立架、角度观看，非路口箭头作用，不凭纸片换名证明独立。',1550:'布袋作门挡有具体位置和作用，不是布袋装棋或沙包抛接；固定重物动作合理性须实际正文审。',1556:'同朗读分享题材，本卡我从只看自己稿到听后排、再问同伴由来，不是长辈听我读。',1557:'同饭桌旧事主题，本卡收住催促后共同听，不凭家人关系换名证明独立。',1559:'与体育结束后谈配合同框架风险，本卡同伴约定止时各说再收球，无新增规则目标，实际成文仍合组。',1560:'同画里空白重新认识目标，本卡自己的成品先保留待重看，旧为看原创画从以为忘画到理解；共同主题风险保留。',1567:'忙慢节奏是教学目标共有，具体约定钟声前送画、后说制作，而非追人、等开演；无原句长短材料。',1569:'围巾是否放回未交代，不能用最后合包推断已在里面；只是部分梗概的感受表达，不称完整原文验收。',1570:'同位置视角目标，具体一船前岸后桥，非高凳与地毯；实际作文仍须检查跨篇同构。',1573:'已经明确我失落、同学先征询再抱我，两个行动角色；拥抱不等于情绪立即消失。',1574:'同姑姑旧兴趣主题，本文旧愿望当下养成并展示记录，不是旧折纸重做小船。',1579:'与家乡菜园清晨同景物，高矮遮牌与学生水壶为本卡校园活动细节，不凭学校换家乡通过独立。',1580:'同船上看岸主题，实际快靠码头且人影渐清，旧为经过两岸屋影退后；保留实际正文相似风险。',1583:'与放学从楼内到门外同动作型描写，本卡只楼梯弯转、汇声至一楼分散，仍待实际全文。',1585:'与白天店门及夜间橱窗都有玻璃叠影主题，本卡书店灯下放书和路过影，未自动认证独立。',1589:'铜铃变化近邻仍实际重复，已替换为纸托褶边展开拢起，非继续换铃名计一篇。',1591:'已替换量米杯同刻线倒米动作，新为干净纱筛托落花看光，不宣称落花继续生长。',1594:'与赠花香的信封共同幻想母题，具体坡折信封、风装香并回云影；实际正文合组查故事框架。',1597:'已替换日历留页转新日的具体旧剧情，新为纸边瀑布接纸添池的幻想空间完成。',1598:'归还尚未来、改地点尚待回复，不等于已在新地还清；收件人小禾应在实际文书称呼体现。',1599:'两组先后已内部商量，老师是否同意仍待查看，不改成已获批准。',1600:'与失物询问同文书事务，但水壶已被管理员确认找到，当前请求暂留，非未知有没有交来。'}
notes=[]
for x in a:
 n=x['nearest_cards'][:2]
 notes.append(dict(sequence=x['sequence'],author='Codex /root/essay_scale AI source card and final question author',author_read_actual_card_and_final_top2_full_briefs=True,read_top2_ids=[y['id'] for y in n],read_top2_full_briefs=[y['content_brief'] for y in n],reason='实际读本卡及初top2全文；修改后只复读发生变化的新近邻。'+risk.get(x['sequence'],'正常主题共享与分数不构成机械拒绝；实际全文与情节独立尚待非作者审和跨批合组，不凭卡的字面唯一计通过。'),independent_review=False,qualified_independent_work=False))
with (B/'1501-1600.author-full-neighbor-assessments.final.actual100.jsonl').open('x',encoding='utf8') as f:f.write(''.join(can(x)+'\n' for x in notes))
s=importlib.util.spec_from_file_location('auditor',B/'audit_second100.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
old=[];files={}
for p in m.OLD_PATHS:
 z=rows(p);old+=z;files[str(p.relative_to(ROOT)).replace('\\','/')]=dict(rows=len(z),sha256=sha(p.read_bytes()))
ids=[x.get('id',x.get('source_card_id')) for x in old];briefs=[x.get('content_brief',x.get('brief')) for x in old]
assert len(old)==len(set(ids))==2200
proof=dict(actual_old_rows=len(old),unique_ids=len(set(ids)),unique_title_and_brief=len(set((x['title'],b) for x,b in zip(old,briefs))),unique_briefs=len(set(briefs)),source_files=files,semantic_independence_established=False)
with (B/'old-card-source-dedup.second100.actual.json').open('x',encoding='utf8') as f:json.dump(proof,f,ensure_ascii=False,sort_keys=True,indent=2)
p=(B/'freeze_first100.py').read_text(encoding='utf8').replace('1401-1500','1501-1600').replace('),1401):','),1501):').replace('sequence_range=[1401,1500]','sequence_range=[1501,1600]').replace('old_card_count_indexed=2100','old_card_count_indexed=2200').replace('old-card-source-dedup.first100','old-card-source-dedup.second100').replace('audit_first100.py','audit_second100.py').replace('cards.1501-1600.revised-v1','cards.1501-1600.revised-v2').replace('1501-1600-neighbors.final-v1','1501-1600-neighbors.final-v2')
p=p.replace("BASE/'1501-1600.bounded-revisions.actual10.jsonl',", "BASE/'1501-1600.bounded-revisions.actual10.jsonl',BASE/'1501-1600.followup-revisions.actual1.jsonl',BASE/'1501-1600-neighbors.final-v1.actual100.jsonl',")
focus={1507:'推荐移椅邀请新成员的小细节，谈邀请怎样具体可见',1508:'联系一次适龄虚构交谈，谈听完后再说自己的事',1509:'理解两种存放与珍惜，也可谈自己会怎样选择',1534:'比较两次递花的时机与行动，谈体贴怎样被看见',1535:'谈这个结束中的期待，保留没有续写出的桥下情节',1536:'推荐转纸让朋友读清的动作，谈共同观看的感觉',1567:'根据钟声前忙送与之后慢讲的行动想象节奏，谈自己的感受',1568:'理解留下最小张便于携带，也可谈自己的纪念选择',1569:'分清取出看看与最后合包的已知动作，保留是否放回未知',1570:'比较船头与船尾各自留意，理解两页旅途画面的不同'}
p=re.sub(r'QUESTION_FOCUS=\{.*?\}\n',lambda _: 'QUESTION_FOCUS='+repr(focus)+'\n',p,count=1)
with (B/'freeze_second100.py').open('x',encoding='utf8') as f:f.write(p)
v=(B/'verify-frozen-first100.py').read_text(encoding='utf8').replace('freeze_first100.py','freeze_second100.py').replace('1401-1500','1501-1600')
with (B/'verify-frozen-second100.py').open('x',encoding='utf8') as f:f.write(v)
print(json.dumps(proof,ensure_ascii=False))
