"""Authored revisions following actual nearest-card reading; preserve initial TSV."""
from pathlib import Path
import csv,json,hashlib
P=Path(__file__).parent
rows=list(csv.DictReader((P/'cards.first100.authored.tsv').open(encoding='utf8'),delimiter='\t'))
changes={
19:('喷泉停下的时候','我和家人在公园围栏外看喷泉，水柱落下后，池面还留着一圈圈波纹。旁边孩子的倒影慢慢清楚，石边挂着小水珠，写喷水到暂时停下的变化，不进水池玩耍。'),
45:('和爸爸摆一列地板火车','下雨不能出门，我和爸爸在地垫上用空鞋盒排火车，分别画出车厢里的虚构乘客。弟弟提出要运一只大玩偶，我们把它安置在较宽的盒中，最后轮流讲下一站，不让人坐上纸盒。'),
49:('喜欢给蔬菜起绰号的外公','外公择菜时把弯黄瓜叫小拐杖，把圆土豆叫胖石头。我给带须的玉米也取一个名字，他认真听又笑着换个叫法，用这次厨房闲聊写幽默，不把绰号当植物学名称。'),
50:('给鼓面画方向的同学','合奏前，负责大鼓的同学用可取下的纸箭头提示自己鼓架放置方向，搬到排练位后先请老师确认稳固，再收起提示纸。用细致准备写专注，不让箭头替代乐谱或指挥。'),
53:('石桥拱洞里的水光','随家人在桥旁有栏杆的步道停留，从安全距离看拱洞下水面的明暗，波纹把桥影揉开，船缓缓经过后光纹又变化。按眼前水光写景，不进入桥洞、不编桥的历史年代。'),
66:('一张铺在桌上的旧报纸','外婆准备把旧报纸垫在桌上做手工，我认出背面是家人曾参加的虚构社区活动消息。我们先把那一小块剪下留存，再用剩余纸面垫桌，写普通物品重新引出谈话，不编真实新闻。'),
68:('把揉皱纸当山的美术老师','美术老师拿起一张用过的白纸，轻轻揉皱后摊开，请我们看凸起与折痕像什么。我先只看到废纸，后来找到一条山脊般的线，她陪我用手指比出路线，写引导观察而非万能夸奖。'),
69:('带大家看台下的同桌','班级戏剧排练时，同桌负责一段面向观众的独白，他请我们分别坐前排和侧面听，再站到讲台边试声音。根据听众回应调整站位，用一次准备写他在意交流，不换声扮多个角色。'),
73:('礼堂舞台前的空座椅','随老师在演出前走进礼堂，从最后一排望向舞台，整齐椅背形成一条条线，帷幕边透出工作灯，脚步声在空座间回响。坐下后再看视角变化，不编舞台机关或擅动设备。'),
79:('镜子里的画家画不了背影','童话里镜中画家想画自己的后背，却总只能看见正面。他先坦白这个难处，请经过的小纸人从侧面描述衣服皱褶，再完成一幅并不完全准确的背影画，感谢帮助，不自称看见未知。')}
ledger=[]
for seq,(title,brief) in changes.items():
 r=rows[seq-1];ledger.append({'sequence':seq,'before':dict(r),'after':{**r,'title':title,'content_brief':brief},'reason':'After reading old-card nearest neighbors, replace potentially shared plot or observation structure with a concrete different action/goal; author check, not independent prose proof.'});r.update(title=title,content_brief=brief)
with (P/'cards.first100.revised.tsv').open('x',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['grade','genre','title','content_brief'],delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
with (P/'initial-to-revised.actual10.jsonl').open('x',encoding='utf8',newline='\n') as f:
 for x in ledger:f.write(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
assert len(rows)==100 and all(40<=len(r['content_brief'])<=90 for r in rows)
print('Revised10; original100 preserved; current100 length40-90 checked')
