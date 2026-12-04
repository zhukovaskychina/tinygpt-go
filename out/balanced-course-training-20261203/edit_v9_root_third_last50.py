import hashlib
import json
from pathlib import Path

src=Path('data/balanced-writing-v1/body-batch-v9/201-300-full-review-input-v1/last50.full-review.input.jsonl')
dst=Path('data/balanced-writing-v1/body-batch-v9/251-300-root-editor-v1')
ops={
251:[('那双平时走路很快、总爱看手表的手，此刻却稳稳地托着下巴','他平时走路很快、总爱看手表，此刻却稳稳地蹲在那里，用手托着下巴'),('如果河水是从左边流过来的，那桥洞里的阴影应该更黑一些才对。','这座小桥通向哪里？我还注意到桥边画了几道小波纹。'),('我愣了一下，赶紧重新审视自己的画。确实，因为太想画出阳光的感觉，我把桥下的颜色涂得太亮了。','我顺着他的手指看过去，告诉他桥的那一头是我想象中的小树林，那几道波纹是河水绕过桥脚的样子。'),('不过，把水面的反光画得亮一点，反而让人觉得河水很清澈，这样改会不会更好？','我觉得这些亮色很有趣，像水面上跳动的小点。你还想在这里画些什么？'),('正在和他一起修补作品的伙伴','正在和他一起讨论作品的伙伴')],
253:[('A4 纸垫在身后','A4 纸放在盆栽后面')],
256:[('咚——哒——"','咚——哒——”'),('没有魔法让河水倒流，也没有惊天动地的奇迹，只是大家都学会了等待。','大家等到最后一个音符落下，才一起轻轻拍起手来。')],
259:[('得先把所有可能都列出来，不能总想着只有一个标准答案','得多听听别人的理由，看看自己的线索有没有说清楚')],
261:[('“目录先生，”“安静”刚躺下就听见翻页声，“能帮我指一下我在哪一页吗？','“目录先生，”刚躺下的“安静”听见翻页声，便轻轻问，“有人来找我时，你能指给他原来的解释页吗？'),('那里写着‘没有声音’','你原来那段解释还好好地留在那里')],
262:[('呼——"','呼——”')],
265:[('我用透明胶带把它固定在《昆虫记》的第 128 页','我用透明胶带把它固定在那本自然读物里谈蝉的一页')],
267:[('一辆红色的尾灯','一辆车的红色尾灯'),('呼——"','呼——”'),('雾气开始剧烈地翻滚，原本静止的白纱被吹得皱皱巴巴，像是要挣脱玻璃的束缚逃出去。','玻璃上的雾面慢慢淡了，原先遮着路灯的一小片地方先清楚起来。'),('几秒后，那团厚重的白雾终于散了大半','过了一会儿，玻璃上的白雾散了大半')],
268:[('每一步都踩在刚被清理过的泥土上','每一步都踩在结实的木栈道上'),('她没说话，只是看着那些空筐','说完，她便看着那些空筐')],
269:[('父亲把钥匙递过来，金属碰撞发出清脆的声响。他推开门，引擎低沉的轰鸣瞬间被厚重的门板吞没，只留下一片昏黄。','父亲拿出钥匙，金属碰撞发出清脆的声响。他推开门，车库里光线很暗，只能看见近处的几道轮廓。')],
272:[('这帽子……"','这帽子……”')],
274:[('小陈','志愿者'),('志愿者志愿者','志愿者'),('书法交流，下午两点在二楼活动室……"','书法交流，下午两点在二楼活动室……”'),('他眯起眼，发现老人的眉头微微皱起，眼神有些涣散，显然刚才那一段语速还是快了。','他看见老人微微皱眉，便停了一下，把刚才那一段重新念慢些。')],
275:[('它随着太阳的移动慢慢缩短','它随着太阳的移动慢慢挪过脚边'),('我们还得再等一会儿，直到下一个需要修鞋的人出现，或者直到师傅决定收摊回家。','我们准备离开了。爸爸把背包提稳，我最后回头看了一眼，空凳和收好的鞋楦仍静静留在摊前。')],
276:[('她并没有在脑子里默念书号，也没有随意翻动私人借阅记录，只是专注地在墙上那张密密麻麻的表格里比对。','她在墙上那张密密麻麻的表格里逐项比对，找到书名后又看了看旁边的位置说明。')],
278:[('“奶奶，您还记得这张画吗？”','“妈妈，您还记得这张画吗？”')],
279:[('被身后的一把大红伞挡住了一半','被斜前方的一把大红伞挡住了一半')],
280:[('班长小雅','班长'),('前排同桌阿杰','前排那位同学'),('“我听见了。”阿杰忽然开口','半分钟后，班长轻声提醒：“时间到，大家说说各自听见了什么。”\n\n“我听见了。”前排那位同学开口'),('是走廊尽头那个修自行车的大爷，他在拧链条，‘咔哒、咔哒’的。','是走廊那头‘咔哒、咔哒’的轻响，像工具碰在了一起。'),('后排的丽丽','后排一位同学'),('那是讲台上老式挂钟的摆锤，一下一下地撞击着金属片，发出沉闷而规律的“当、当”声','那是讲台上方挂钟传来的“嗒嗒”声，一下一下，轻而规律'),('“好了，时间到。”小雅轻声提醒。','“好了，继续整理吧。”班长轻声提醒。')],
282:[('线轴','线板'),('那根收好的线板','那块收好的线板')],
284:[('这里要少浇点，太阳大。','这一排浇好了，我们去下一处。'),('水壶空了大半，他提起空壶','等壶里的水用完，他提起空壶')],
287:[('这个打星，代表他当时觉得好听，特意记下来的。','这颗星是我们听完后画的，记下当时喜欢的曲子。')],
289:[('北斗七星被拉得细长，猎户座腰带上的三颗星甚至排成了直线','有人把几颗小点连成了纸船，我则在另一角画了一条长长的小路'),('不是为了学习知识，只是为了重温那个午后','不是拿它来确认真实星座，只是为了重温那个午后')],
293:[('小杰','同伴'),('大象这么高，肯定过不去','大象的身子比开口宽，肯定过不去')],
296:[('它没有变成真正的车票','它没有重新变成有效的乘车凭证'),('小明','小朋友')],
300:[('那你喜欢什么样的歌呢？是像小溪哗啦啦那样吵闹的，还是像大鼓咚咚咚那样响亮的？或者是像小猫呼噜呼噜那样温柔的？','那你喜欢什么样的歌呢？我在信里画了三种记号：波纹代表轻柔的流水歌，圆点代表响亮的鼓歌，弯线代表小猫的呼噜歌。你选哪一种，就让一片带着那种记号的纸叶落下来吧。'),('呼——"','呼——”'),('歌声在山谷里回荡，没有回声，也没有回应','歌声在山谷里回荡，没有新的回应')],
}
rows={r['sequence']:r for r in [json.loads(x) for x in src.read_text(encoding='utf-8').splitlines()]}
assert len(ops)==24
# Preflight all edits in memory before creating the output directory.
out=[]
for seq,changes in ops.items():
    r=rows[seq];body=r['body_raw'];trail=[]
    for old,new in changes:
        count=body.count(old);assert count>0,(seq,old)
        before=hashlib.sha256(body.encode()).hexdigest();body=body.replace(old,new)
        trail.append(dict(old=old,new=new,count=count,before_sha256=before,after_sha256=hashlib.sha256(body.encode()).hexdigest()))
    m=r['job']['metadata']
    out.append(dict(sequence=seq,parent_document_id=r['job']['id'],grade=m['grade'],genre=m['genre'],title=m['title'],artifact_scope=m['artifact_scope'],source_card=m['content_brief'],source_input_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),source_body_raw=r['body_raw'],source_body_sha256=r['body_raw_sha256'],body_raw=body,body_raw_sha256=hashlib.sha256(body.encode()).hexdigest(),operations=trail,edit_kind='explicit synthetic editorial revision, not original teacher response',author='root AI',independent_review_pass=False,source_card_all_details_pass=None,training_ready=False,deployment=False,new_independent_work_count=0))
dst.mkdir(exist_ok=False);p=dst/'edits.actual24.candidate.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
    for r in out:f.write(json.dumps(r,ensure_ascii=False)+'\n')
print(json.dumps(dict(path=str(p),rows=len(out),sha256=hashlib.sha256(p.read_bytes()).hexdigest()),ensure_ascii=False))
