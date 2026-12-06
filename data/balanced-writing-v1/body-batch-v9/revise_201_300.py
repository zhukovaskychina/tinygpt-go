from pathlib import Path
import csv,json
P=Path(__file__).parent;rows=list(csv.DictReader((P/'cards.201-300.authored.tsv').open(encoding='utf8'),delimiter='\t'))
changes={
203:('鞋里倒出的小石子','散步时我觉得一只鞋硌脚，告诉妈妈后在干净长椅上坐稳，脱下鞋倒出一颗小石子。穿回去再走两步舒服了，我把发现讲给爸爸听，写一次实际处理，不赤脚追跑或编受伤。'),
225:('我给照片添了对话框','我挑一张只拍到自家玩偶的照片，在纸上画两个对话框，编它们争论谁先睡觉的短话。弟弟读后笑着添一句，我们注明这是想象小剧场再收进册子，不冒充真实记录。'),
229:('允许第二个谜底的舅舅','舅舅出自己编的谜面圆圆一张脸，我猜盘子，他原想钟面，却承认线索不够。听我说理由后，他加上有数字和指针再让大家猜，用这次小交谈写爱动脑又肯调整，不冒称传统谜语唯一解。'),
231:('先蹲下找画面的摄影老师','社区摄影体验里，老师请孩子先挑自己感兴趣的普通落叶，再蹲到同样高度看构图。我指出一片卷边，他移开挡住视线的小石子后请我看，写认真对待孩子观察，不拍陌生人或编专业参数。'),
236:('一只凹凹凸凸的纸蛋托','家里留下一个干净纸浆蛋托，凹槽排成几行，中间凸起隔开位置，边缘有粗纤维。我把它用来临时摆几颗圆纸球，写形状与再利用，不放入口食品或宣称能承受任意重量。'),
238:('字典里请一天假的词','童话字典里的忙碌想休息一天，先请目录帮读者指到自己原来的解释页。它在幻想书页旁的小床睡一会儿，醒后回原位继续工作，不让别的词冒充同一意思，也不改变真实词义。'),
245:('托着小球走一圈','体育游戏中我和同伴各用纸盘托一只软小球，在老师划定的平地慢走绕过标志。球滑向盘边时先停稳调整，两人都完成后比较自己的走法，收好道具，不奔跑推挤或设必胜剧情。'),
251:('食堂收餐盘处的午后','午饭后我在食堂开放通道等家人，看归还餐盘的队伍慢慢变短，盘子轻碰有清脆声，工作人员把空筐推到旁边。人散后留下擦过的桌面水痕，只描写外部所见，不编后厨消毒流程。'),
265:('一根绳子围出的游戏场','我们在老师指定的空地用短绳摆一个不围人的椭圆，让纸折动物按故事情节住进去。我发现大象纸偶放不下，和伙伴商量把入口留宽，游戏结束收绳，不把绳当攀爬或拉人器具。'),
270:('水族馆的暗走廊','和家人沿水族馆参观通道慢走，展缸灯把鱼的轮廓照亮，水面轻晃，玻璃外人影与缸内景物一度相叠。靠近允许位置再分清，写明暗与透明层次，不编物种知识或说鱼自己发光。'),
271:('菜畦里走过的洒水声','参观开放菜园时，我站在指定步道，看工作人员用水壶浇近处一排苗，湿土颜色渐深，远处未浇的畦面仍浅。水声随他走远变轻，写观察顺序，不猜水量、品种或自动灌溉原理。')}
titles={231:None,252:'影幕从暗到亮',294:'家人保留的旧节目单'}
ledger=[]
for seq,(title,brief) in changes.items():
 r=rows[seq-201];before=dict(r);r.update(title=title,content_brief=brief);ledger.append({'sequence':seq,'before':before,'after':dict(r),'reason':'Full nearest-brief author audit: replace possible shared concrete event/observation, or fix word-meaning conflict before freeze; not independent prose approval.'})
for seq,title in titles.items():
 if title is None:continue
 r=rows[seq-201];before=dict(r);r['title']=title;ledger.append({'sequence':seq,'before':before,'after':dict(r),'reason':'Match title to actual beginning/end scope without claiming unsupported action.'})
assert len(rows)==100 and all(40<=len(r['content_brief'])<=90 for r in rows)
with (P/'cards.201-300.revised.tsv').open('x',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['grade','genre','title','content_brief'],delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
with (P/'201-300.initial-to-revised.actual13.jsonl').open('x',encoding='utf8',newline='\n') as f:
 for r in ledger:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
print('100 revised cards;11 content revisions+2 titles; actual ranges40-90 verified')
