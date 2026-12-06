"""Authored natural query candidates, bound to immutable edited prose SHA.

The map is an editorial proposal. Independent final query/body review is still
required; source card constraints are not automatically promoted into prompts.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data/balanced-writing-v1/body-batch-v7/minor80-editor-v1/bodies.candidate.jsonl'
SOURCE_SHA='5e859f0019b80b0ce353f4925c904cef48f011f982de34d7ae18422d4c0a3897'
OUT=ROOT/'data/balanced-writing-v1/body-batch-v7/minor80-natural-query-v1'

# number -> (natural substantive request, exact supporting body quotation).
# These are authored after reading actual edited bodies, not inferred from title.
SCENES={
1:('写我陪外婆学发微信语音，她自己试着说话、听回放时的动作和心情。','外婆听着回放，忍不住大笑起来'),
2:('爸爸加班晚归，我给他留配菜，等他到家后端面陪他吃。请把这件小事写具体。','妈妈重新煮好面，我赶紧端上一碗热腾腾的面条'),
3:('写我翻爷爷的旧相册，听他讲年轻时骑自行车上班的往事，再说说我的感受。','爷爷骑着一辆旧自行车'),
5:('写妹妹给家人讲故事，中途紧张忘了，我递给她提示卡后她接着讲完的过程。','我从口袋里掏出一张她画过的提示卡'),
6:('写我和弟弟在家人的帮助下种葱、轮流照料，再把几天里的变化画下来的小故事。','我们把每天看到的变化都画在纸上'),
7:('写雨天我和爸爸去接妈妈，我听到提醒后把伞向妈妈移过去的经历。','将伞向她那边移了移'),
9:('写停电时一家人在客厅办小音乐会，我漏了一拍，家人接上，来电后我们还接着唱。','来电了，家里重新亮起了灯光'),
15:('写我用零用钱给哥哥挑生日礼物，发现一本素描本太贵后，怎样另选能负担的礼物。','终于找到一本价格在预算内的素描本'),
19:('写我帮妈妈择菜时，听她讲童年朋友的趣事，又一起看旧照片的情景。','妈妈从抽屉里拿出一张旧照片'),
21:('写一段虚构的家庭小事：小侄女把姑姑叫成姐姐，我用相册陪她认称呼，临走时她终于叫对。','其实该叫我姑姑'),
22:('写我拿字谜问妈妈，她也有不会的时候，我们一起讨论字形、翻字典找答案。','我们俩一起讨论起来'),
24:('写我起初担心弟弟弄丢拼图，后来把拼图借给他，又一起找缺块、收好的经历。','我们俩一起翻找，终于在角落里找到了那块拼图'),
25:('写母亲节我折纸花，留下第一朵不太齐的花，又做第二朵，最后和妈妈一起看折痕。','第一朵虽然不太完美，但我还是保留了下来'),
26:('写我到叔叔的小菜园观察干豆荚和嫩豆荚，回屋把两种样子画下来的经历。','仔细描绘了干透的豆荚和还嫩的豆荚'),
30:('写搬家具时发现旧饭桌上的画画印记，爸爸讲起往事，我想起一家人围桌吃饭的日常。','那是我小时候用蜡笔在桌上画画留下的痕迹'),
31:('写我练吉他换和弦总停顿，按老师的提醒把两指动作分开慢练，最后有了一点进步。','单独慢练两个关键手指的位置'),
33:('写第一次听适合儿童的音乐会，我从只觉得声音大，到听介绍后试着辨认乐器声音。','主持人开始介绍每个乐器和它们的声音特点'),
36:('写一段虚构的阅读经历：同学推荐一本不具真实书名的原创科幻故事，我读到人物的选择后和推荐者交换感受。','一本同学推荐的原创科幻故事读本'),
37:('写爸爸妈妈在小区空地陪我学骑车，从紧张盯前轮，到看前方、独自骑出一小段的过程。','我试着自己骑了一小段路，然后慢慢停下来'),
38:('写兴趣课上我捏陶泥小碗，调整手指力度、等作品晾放和老师烧制，再拿到成品的经历。','等烧制后再取回'),
40:('写我学着读一页新琴谱，先慢数拍子找音符，回家练习后逐渐有了信心的过程。','回家后，我坐到琴前反复练习那几小节'),
41:('写一次虚构的书评练习：读完原创故事读本，我第一稿只讲剧情，听到提醒后补上具体感受。','我写的第一稿几乎全在讲剧情'),
42:('写教练陪我在浅水区练习游泳换气，从池边学动作到下水尝试时的紧张和变化。','接着，教练让我尝试下水练习'),
43:('写我跳绳总被绳子绊住，听同伴建议跟着落地声找节奏，大家轮流数数、互相练习。','只听绳子落地的声音'),
48:('写我当象棋比赛的小观众，忍住不提示，把想法先记下来，等一局结束后再请教棋手。','将自己想到的走法记在了纸上'),
52:('写我在羽毛球友谊赛里学记分，起初只顾看回球，后来学会先记分再报分。','提醒我要先记分再报分'),
58:('写妈妈教我给舞蹈服系蝴蝶结，我反复试、检查松紧，最后能自己系好的过程。','发现蝴蝶结系得稳，松紧也合适'),
59:('写小组给一段原创秋景故事配声音，我用敲桌声尝试配雨声、脚步声，并和朗读配合。','小组给一段原创秋景故事配音'),
63:('写我和家人打扫阳台、给花盆换位置，我先垫报纸再轻搬小盆，最后整理干净。','先铺好旧报纸接散土，再搬轻的小盆'),
64:('写一个晴天午后，我和家人一起晒被子、收被子的情景，写出动作和感受。','我们收起被子，对齐两角，仔细折叠好'),
68:('写一个早晨我和家人在菜地摘豆角，学着看能采的豆荚、轻摘不拉藤，再回家择豆角。','小心翼翼地摘了几根成熟的豆荚'),
69:('写周末我洗自己的运动鞋，取出鞋带、慢慢清理泥土，再把鞋和鞋带分开晾干的经历。','鞋带也单独放在一边，等待风干'),
71:('写轮到我照顾班级植物角，我看土的湿润情况，按老师的说明分别处理，最后擦水、做记录。','我对照老师给的照料说明'),
74:('写周末我给拥挤的书桌做整理，分好资料和玩具，腾出地方后再坐下来写作业。','我终于腾出了足够的空间'),
76:('写我和妈妈参加社区旧报纸回收，理齐散页、捆好、搬能搬动的小捆，再记录数量的过程。','我负责搬运那些我能搬动的部分'),
82:('写我和家人扫院子落叶，遇到风吹散叶子后改变做法，最后把院子收拾好的经历。','一阵风吹过，叶子又散开了'),
85:('写我在低晾架上挂袜子，发现两只夹在一起便重新分开，傍晚再检查、收叠晾干的衣物。','我轻轻分开它们，让风可以更好地吹过'),
95:('写我和朋友在有风的操场打羽毛球，挪到较避风的位置，轻打找感觉后慢慢增加回合。','寻找一个较为避风的地方继续练习'),
106:('写我陪奶奶到公园做早操，跟着她的节奏练习，再请她教一个简单动作的经历。','教了我一个简单的扭腰动作'),
109:('写班级耐力练习中我想停下，听老师提醒放慢为走跑交替，完成自己预定一圈的经历。','完成了预定的一圈'),
110:('写体育课同学忘带球拍，我借给他，大家轮流练习，他下课后归还的故事。','小明把球拍还给我'),
120:('写学校封闭场地里的自行车慢骑活动，我原以为容易，实际才发现保持平衡很不简单。','保持平衡最重要，速度不是关键'),
123:('写出门前我把左右鞋穿反，妹妹提醒后我换好鞋，家人善意打趣的小插曲。','我先把左右两只鞋换回正确的位置'),
125:('写家里拆包裹后，小猫钻纸箱、探头看球、又出来玩的小事，多写观察到的动作。','直接跳出了纸箱，径直向球走去'),
129:('写午后我在教室背起书包才发现特别轻，原来课本还在桌边，我把它们装好的小事。','才发现课本还放在桌边'),
131:('写排练小品时同伴抢先接台词，我们愣住后从上一句重新练，再把这次小插曲记下。','可我还没开口，他就抢先接了一句'),
132:('写我在客厅做操时邀请爸爸一起学，我放慢示范，他认真跟着练的有趣过程。','爸爸站起来，认真地模仿我的动作'),
135:('写一次豆子发芽观察：原来那组熟豆没有发芽，我请教老师后另取生豆，重新观察并记录。','我回家另取生豆，开始新一组观察'),
142:('写我给朋友讲笑话，自己先笑到停不下，重新慢慢讲完后大家会心微笑的小故事。','我突然发现自己笑得停不下来'),
145:('写我和家人在走廊轻声试一次回声，听见声音延后回来，又决定不打扰邻居的经历。','我们没有再试，只把这次听到的变化记在心里'),
147:('写烘焙活动中我压的饼干形状不齐，大人负责烤，出炉后大家却说像不同地方的有趣小事。','这像不像一座小岛'),
148:('写午休前的猜动作游戏，有同伴睡着后大家安静比划、忍住笑，体贴地让他休息。','决定不再出声，让晓晓好好休息'),
149:('写我画自画像不小心把嘴边线画长，带到学校被说像胡子，又画一张认真版作比较的小事。','两张自画像放在一起'),
153:('写一次课堂阅读后的复述练习：讲原创小动物故事时，分清原有情节和自己创编的心理、经过。','接下来的心理和帮助小鸟的经过，是我自己创编的'),
154:('写一段虚构的阅读感受：读到一句告别祝福，我想起送别搬家朋友的经历，又在班里分享。','这句话让我想起了自己送别搬家的朋友的情景'),
156:('写我和同桌练朗读，对故事中的句子读出不同心情，彼此解释，再试着换一种语气读的经历。','我们各自读了几遍，尝试着理解对方的感受'),
157:('写我读动物科普书时边画图边记问号，向妈妈请教，但仍留下一个要继续查的问题。','这个问题我们还要一起查资料，先把问号留下来'),
158:('写我看到旧故事书上妈妈小时候的铅笔感想，另纸写自己的想法，再问她当时为何这样想。','我把这张新纸夹在妈妈写字的那一页旁'),
160:('写我面对稍厚的儿童小说，从想一口气读完到分次阅读、记录停读位置和疑问的变化。','记下停读的位置，依依不舍地合上书页'),
161:('写晚饭后我和爸爸交换适龄的书，各读一段、互相讲发现，感到彼此关注的细节不同。','我们各自分享了自己注意到的细节'),
162:('写我读小诗中的月亮比喻，从想象画面到联系一家人中秋赏月的回忆，说说自己的理解。','我想起了自己在中秋节时，和家人一起赏月的情景'),
170:('写我按原创故事里的树、桥和小路画一幅画，另添落叶色彩，并说明哪些是自己想象的。','小路上的落叶和颜色是我自己想象后添上的'),
171:('写一位愿意听人讲话的同桌，用课间聊天和小组交流中的具体对话，写出他的习惯以及一次提醒。','耐心地等待其他同学说完'),
172:('写我陪家人去修布鞋时看见的修鞋师傅，通过选线、穿针、缝补的动作写他的认真。','小心翼翼地把新线穿进针眼'),
176:('写爱问为什么的妹妹，她对家里的现象提出猜想，我陪她找资料，也保留暂时没找到的答案。','但并没有直接的答案'),
181:('写清晨从楼门走到社区小广场的所见所闻：晨光、晨练的人、鸟声，以及渐渐热闹的变化。','从楼门走出，穿过小区的小径'),
182:('写秋天沿河堤步道走到小桥、再上桥回望的景色，注意脚下落叶、岸边草色和水面倒影。','随后沿步道走上桥面'),
183:('写雨天和家人在公交站等车时看到和听到的景象，直到上车后回望站亭。','透过车窗，我回头望了一眼那个熟悉的站亭'),
185:('写冬日傍晚步道旁的一张露天长椅，写薄霜、斜阳、行人和天色渐暗的变化。','太阳已经西斜，余晖洒在长椅上'),
189:('写在开放步道小桥旁听流水、站在桥上看水纹倒影的感受，描写声音和光影的变化。','我靠在栏杆内侧，仔细聆听桥下的流水声'),
191:('写一个陪伴我很久的帆布书袋，介绍颜色、布纹、补丁和提带，再联系一次去图书馆的经历。','书袋的两侧有几个小小的旧补丁'),
192:('写家里的一本纸质地图册，介绍封面和常翻的页角，再写家人出游前一起研究路线的情景。','每次家人出游前，我们都会翻开这本地图册'),
193:('写窗台上一块普通的小石头，描写形状、手感和颜色，联系一次和妈妈散步的记忆。','形状不规则，像是一只蜷缩的小手'),
194:('写外婆送的布面针线包，介绍封口、小口袋和针插，再写陪外婆取线、收好的温暖片段。','针线包的封口系着一个小小的蝴蝶结'),
195:('写一本薄薄的练习本，描写封皮、纸页和擦改痕迹，再用一页练字的变化写出它的意义。','第三遍，字迹变得工整了许多'),
196:('写家里保存的旧木陀螺，描写木色、纹理和试转时由快到慢的变化，联系妈妈讲的童年趣事。','妈妈说，她小时候也玩过这样的陀螺'),
197:('写我的眼镜盒，介绍外壳、软垫和合盖声音，联系睡前把眼镜收好的日常习惯。','每天晚上睡觉前，我都会习惯性地将眼镜放回眼镜盒'),
199:('写画桌上的一块普通橡皮，从方正到磨圆的样子，结合擦改铅笔画的动作写它的陪伴。','纸上的铅笔痕迹一点点消失'),
200:('写班级音乐课上用的小铃鼓，描写鼓面、金属片和声音，再写我跟着老师练节拍的经历。','老师让我们每个人轮流拿着小铃鼓'),
}


def dumps(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(s):return hashlib.sha256(s.encode('utf8')).hexdigest()
def file_sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def build(out=OUT):
    assert file_sha(SOURCE)==SOURCE_SHA
    if out.exists():raise FileExistsError('refuse overwrite '+str(out))
    docs=list(map(json.loads,SOURCE.read_text(encoding='utf8').splitlines()))
    assert len(docs)==len(SCENES)==79
    rows=[]
    for d in docs:
        n=int(d['parent_document_id'].rsplit('-',1)[1]);scene,evidence=SCENES[n]
        assert evidence in d['body'] and d['body_sha256']==sha(d['body'])
        grade={4:'四',5:'五',6:'六'}[d['grade']]
        query=f'请帮我写一篇适合小学{grade}年级的习作，题目是《{d["title"]}》。{scene}'
        assert not any('【'+x+'】' in query for x in ('对话','作文','解题','推理','工具','推导'))
        assert '\r' not in query and '\n' not in query
        row=dict(query_id=d['document_id']+'-natural-query-v1',document_id=d['document_id'],
            parent_document_id=d['parent_document_id'],original_work_id=d['original_work_id'],
            body_sha256=d['body_sha256'],title=d['title'],source_title=d['source_title'],
            title_was_explicitly_edited=d['title']!=d['source_title'],grade=d['grade'],genre=d['genre'],
            final_query=query,final_query_sha256=sha(query),body_evidence=[dict(quote=evidence,
              start=d['body'].index(evidence),end=d['body'].index(evidence)+len(evidence))],
            source_card_id=d['provenance']['source_card_id'],source_card_sha256=d['provenance']['source_card_sha256'],
            source_candidates_sha256=SOURCE_SHA,source_candidate_row_sha256=sha(dumps(d)),
            source_brief=d['source_metadata']['content_brief'],policy_sha256=d['provenance']['policy_sha256'],
            query_basis='AI editor read actual full prose and source card; substantive scenario authored per parent',
            query_is_not_original_teacher_input=True,final_query_review_required=True,
            body_review_is_separate=True,final_query_review_pass=False,training_ready=False,deployment=False,
            narrative_scope='fictional composition setup; not asserted user biography',
            unsupported_source_card_requirements_not_promoted=True)
        rows.append(row)
    out.mkdir(parents=True)
    path=out/'queries.candidate.jsonl';path.write_text(''.join(dumps(x)+'\n' for x in rows),encoding='utf8',newline='\n')
    m=dict(source=str(SOURCE.relative_to(ROOT)),source_sha256=SOURCE_SHA,rows=len(rows),
           unique_parents=len({x['parent_document_id'] for x in rows}),
           original79_candidates_untouched=True,final_query_review_required=True,training_ready=False,
           query_sha256=file_sha(path),title_edits=[x['parent_document_id'] for x in rows if x['title_was_explicitly_edited']],
           by_grade=dict(Counter(str(x['grade']) for x in rows)),by_genre=dict(Counter(x['genre'] for x in rows)),
           query_authorship_is_not_independent_review=True,script_sha256=file_sha(Path(__file__)))
    (out/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    return m


if __name__=='__main__':print(json.dumps(build(),ensure_ascii=False,indent=2))
