from pathlib import Path
import csv,json
P=Path(__file__).parent
rows=list(csv.DictReader((P/'cards.101-200.authored.tsv').open(encoding='utf8'),delimiter='\t'))
changes={
116:('喜欢留贴纸的妹妹','妹妹拆礼物时总先看看包装上能完整取下的小贴纸，贴到自己的空白本里。她把花和圆点排成想象花园，叫我看哪页还留空，用选择、轻揭和安排图案写兴趣，不另编礼物价值。'),
118:('沙坑里留下的车轮纹','在开放公园儿童沙区旁，我和家人看清洁小车驶过留下两条轮纹，近处沙粒有细小高低，旁边鞋印方向不同。工作人员走开后只在允许处观察，写纹路而不追车或推断车辆型号。'),
132:('面馆门口的竹蒸笼','和家人站在面馆候餐线外，看成摞竹蒸笼的浅深颜色、盖沿水珠和大人掀盖时散出的热气。目光从近处竹纹转向店内忙碌身影，只作场景观察，不靠近蒸汽或编食品工艺。'),
143:('给一场饭局找座位','家中聚餐前，我帮大人把椅子摆到桌边，发现弟弟坐高凳脚够不着地。先请家人换合适的稳椅，再把常用小碗放到他手边，写一次具体照顾，不自己锯改家具或用纸盒垫高。'),
155:('一只陶土小口哨','介绍体验课上买到的陶土小口哨，外形像一只圆鸟，尾端留吹口，表面有手绘花纹。我在老师允许时轻吹一下，听声音再擦净收好，不编内部气道或保证任何陶泥都能吹响。'),
165:('翻到作文本背面的画','我准备把写满的练习本收起，翻到最后才发现早先随手画的一排小屋。弟弟想把它们剪下，我先问家人再沿空白边保留整页，贴进自己的小画册，写偶然发现与取舍，不编它成了获奖作品。'),
166:('晚饭前认出的一段脚步','我在屋内听见熟悉的拖鞋声，以为爸爸回家，抬头却发现是弟弟穿大人的拖鞋玩。我们都笑起来，家人请他换回合脚的鞋，我讲自己为何猜错，写声音和一次生活小误会。'),
170:('喜欢观察橱窗的同伴','等家人办事时，同伴留意到公共橱窗里纸做的面包，先看灯光下的折边，再把旁边真假物品的不同指给我。离开时他画下最喜欢的一只，用实际观察写好奇，不碰玻璃或编商家工艺。'),
171:('长凳下面的小世界','在家人陪同下站在公园长凳旁，蹲低看凳脚间的草、靠背影子和一片卡在石缝的落叶。有人坐下后阴影变了，我起身让开，写平常忽略的近地景物，不钻凳底或乱动陌生物品。'),
173:('小店卷帘门升起时','清晨随家人站在步行街安全处，看店主从里面缓缓升起卷帘门，门内货架由一条缝逐渐露出，地上光线变宽。卷帘停稳后顾客才走近，写开门过程的视野变化，不碰运行设备。'),
182:('一张没有送出的同学卡','学期末我替同伴准备一张写着虚构祝福的卡片，却发现里面一件趣事可能让他难为情。我私下问他是否愿意提起，听到不愿意就另换一句普通感谢，当面送卡，不擅自公开旧事。'),
184:('在家里试一次反向找物','和家人玩自己设计的小游戏，我先摸一件遮住的小物说出粗细软硬，再由家人到已摆好的几件物中找出相应那件。一次描述不够清楚就增加可摸到的细节，结束揭开核对，不写魔法读心。'),
187:('会向等待者点头的引导员','校外活动散场时，交通引导员先请等候家长留出步行通道，看到一位孩子停下系鞋带就示意车辆再等片刻。通道清楚后向配合的人点头，写手势与分寸，不让儿童参与指挥车辆。')}
title_changes={114:'小盒里留下的栗子',150:'给我挑鱼刺的爷爷',159:'邮票想留下旅行日期',161:'给旧玩偶画一张肖像',200:'道具归还说明'}
ledger=[]
for seq,(title,brief) in changes.items():
 row=rows[seq-101];before=dict(row);row.update(title=title,content_brief=brief);ledger.append({'sequence':seq,'before':before,'after':dict(row),'reason':'Author read full closest old/first100 briefs; replace a potentially shared core event/observation rather than count a role/object substitution as new.'})
for seq,title in title_changes.items():
 row=rows[seq-101];before=dict(row);row['title']=title;ledger.append({'sequence':seq,'before':before,'after':dict(row),'reason':'Title corrected to actual unchanged body plan, not a prose quality approval.'})
assert len(rows)==100 and all(40<=len(x['content_brief'])<=90 for x in rows)
with (P/'cards.101-200.revised.tsv').open('x',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['grade','genre','title','content_brief'],delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
with (P/'101-200.initial-to-revised.actual18.jsonl').open('x',encoding='utf8',newline='\n') as f:
 for x in ledger:f.write(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
print('100 revised cards;13 whole-situation revisions+5 actual title fixes; initial preserved')
