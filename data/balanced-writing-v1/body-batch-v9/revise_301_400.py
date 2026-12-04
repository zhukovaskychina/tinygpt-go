from pathlib import Path
import csv,json
P=Path(__file__).parent;rows=list(csv.DictReader((P/'cards.301-400.authored.tsv').open(encoding='utf8'),delimiter='\t'))
changes={
 '家里的白纸菜单板':('等一杯不烫的豆浆','家人制作早餐豆浆时，我只在安全位置听设备声音，再帮摆杯子。由大人确认煮熟并放到不烫后倒好，我们坐下尝味道、说各自喜欢怎样喝，写等待与陪伴，不教机器操作或编营养疗效。'),
 '一只装纸星星的玻璃罐':('能看见根的水培小瓶','家人用透明小玻璃瓶养一枝已确认可水培的绿萝，细白根伸在水里，瓶口留着枝茎，外面贴一张无姓名的小画。我只观察根与水线的位置，不编所有植物都能长期水养或让根露水外仍在水中。'),
 '和同伴试一次慢传球':('慢慢叠起的小沙袋','体育游戏中我和同伴在软垫上轮流放小沙袋，每放一袋先看底部是否歪。发现倾斜就一起停下取下上袋，重新摆好再试，最后留一座矮矮的小塔，按老师要求收袋，不攀踩或强设获胜。'),
 '春风吹过的一排纸灯':('体育馆墙边的软垫','在老师允许位置看体育馆墙边叠着的软垫，侧面颜色不同，靠下的垫边有浅压痕。老师取一块铺到地上后，墙边空出一道亮处，写堆叠到展开的场景，不让孩子搬重物或编材料性能。'),
 '枕头里的小剧场':('枕头里的海上小戏','明确幻想枕头里有小剧场，舞台随睡梦里的呼吸轻轻摇，纸偶想演一段海上航行。大家先商量把摇动当海浪，船靠到布做的小岸后结束演出，合幕休息，不把梦戏说成真实航海办法。'),
 '给午间阅读的温馨提醒':('植物角的观察记录','写一则虚构观察记录：十月十二日午间看班级一盆绿萝，见一片叶子有小破口，附近未看见虫，原因尚不确定，下次继续观察。落款观察小组，只记已见现象，不把未看见虫推成绝无虫害。'),
 '和爸爸试读同一封信':('隔着一排座位的招手','随爸爸乘公交车时相邻座位不够，我坐在他看得见的另一排。坐稳后我们相视招手，我留意一路的站停，到站爸爸先来到我身旁再一起下车，写短暂独立感，不让孩子独自乘车或编站名。'),
 '走得太快的日历页':('日历页想留下一个周末','童话一张日历页舍不得结束，想被留下作纪念。我先请它画出这一天最喜欢的小事，再把它收进纪念册，日历照常翻到新一天，旧页安心躺好，不让真实日期为它停住或倒退。'),
 '给广播稿的更正说明':('更正作品的合作署名','为虚构班级广播写更正，原稿把一幅合作纸画说成组长一人制作，实际由该组四人共同完成，已向组长核实，现更正为小组合作。落款广播小组，日期五月十日，不编真实姓名或宣称全校已知。'),
 '同一个窗框的四张小画':('饭后画的一张座位图','家庭午餐后我凭记忆画圆桌座位，记得自己坐外婆旁边，却把妈妈的位置画错。私下请她确认在外婆对面后改图，写记忆核对的小趣味，不把别人的位置随意挪成自己已确认的事实。'),
 '先看试用反馈的班长':('等大家站好再拍照的班长','小组活动后拍一张自留合影，班长看见一名同伴在旁边系鞋带，先请老师等一会儿。等对方站到大家身边才请老师拍，之后询问各人是否愿意班内展示，写具体照顾，不代所有人同意。'),
 '斜坡尽头的晾晒台':('沙滩边退去的一线泡沫','和家人站在工作人员指定的安全观景处，看远处浪边留一线白泡沫，随后碎成小点，湿沙颜色较深，浪再来时线条改变。写一次前后景与声音，不靠近浪线、编潮时或认未知海洋物种。'),
 '班级展板背后的空墙':('班级展板背后的空墙','布展后从允许位置看展板背面，支脚落地，空墙露出旧胶痕，展板边经过的人把影子投到侧墙空处。再转到正面看作品颜色，不让影子穿过不透明展板或保留离场者的旧动作。'),
 '等一句好问题的老灯塔':('给海鸟搭小舞台的灯塔','童话老灯塔想请海鸟演一场小影子戏，先把小幕布放在背海一侧，用单独的小灯照纸偶，保持主灯原状不遮挡。大家演完一起收幕，完成一次安静聚会，不当真实灯塔操作指南。')}
titles={'读到一把没用上的伞':'读到一把换了用处的伞','没照着说明摆的拼图':'示例图以外的小屋','愿意收回一句夸奖的爸爸':'把夸奖说具体的爸爸'}
ledger=[]
for i,r in enumerate(rows,301):
 if r['title'] in changes:
  before=dict(r);title,brief=changes[r['title']];r.update(title=title,content_brief=brief);ledger.append({'sequence':i,'before':before,'after':dict(r),'reason':'After full nearest-card reading replace a shared concrete plot/observation or resolve causal/physical-state mismatch, before freeze; not independent prose approval.'})
 elif r['title'] in titles:
  before=dict(r);r['title']=titles[r['title']];ledger.append({'sequence':i,'before':before,'after':dict(r),'reason':'Title must match actual selected action/outcome; no retroactive claim of original draft compliance.'})
assert len(ledger)==17 and all(40<=len(r['content_brief'])<=90 for r in rows)
with (P/'cards.301-400.revised.tsv').open('x',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['grade','genre','title','content_brief'],delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
with (P/'301-400.initial-to-revised.actual17.jsonl').open('x',encoding='utf8',newline='\n') as f:
 for r in ledger:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
print('14 full-content/constraint revisions+3 titles; all100 40-90 chars')
