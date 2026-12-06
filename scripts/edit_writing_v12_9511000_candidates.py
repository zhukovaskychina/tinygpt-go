"""Explicit local candidates; edited prose awaits a different full-text reviewer."""
import difflib
from datetime import datetime
from review_writing_v12_9511000 import INPUT,EXPECTED,OUT,rows,sha,tsha,dig,canon,write
EDITS={
952:[('我攥着那本崭新的素描本','给共同朋友准备生日礼物时，我攥着那本崭新的素描本'),('生日那天，阿明收到两份惊喜。','生日那天，我们的朋友收到两份惊喜。')],
953:[('“喜阴怕晒，每天喝水”','“留意叶子，和家人一起照料”'),('明天，我要记得按时给它浇水哦。','明天，我要再看看叶子和盆土的样子哦。')],
955:[('那是她刚画好的教学小图，边角还沾着橡皮屑。','那是她第一次给我们上课前画的教学小图，边角还留着橡皮擦过的痕迹。'),('“同学们，今天是我第一次给你们上课，如果哪里讲得不清楚……"她顿了顿，把那张画着太阳和雨滴的纸举高，“我就靠它来救急。”','“同学们，第一次给你们上课时，我也担心自己讲不清楚。”她顿了顿，把那张画着太阳和雨滴的纸举高，“当时我就想，遇到难处可以靠它来救急。”'),('其实我也很紧张，怕把知识讲碎了。','那时我也很紧张，怕自己讲不清楚。')],
957:[('获胜者不是看谁说得最厉害，而是看哪一对搭档的故事最让人笑出声。','这个双人游戏不分胜负，两个人一起完成故事就好。'),('如果卡住了，可以互相提示，但不能直接说出答案。','如果卡住了，可以互相提示，给对方留出想象的空间。')],
958:[('第一次少年要出门时，动作特别快，眼睛只盯着车票和车门，心里好像装满了“快点走”的念头，连回头看一眼都没顾上。','第一次少年离家只急着上车，我仿佛看见他眼睛盯着车门、脚步匆匆的样子。'),('还特意问：“家里有什么东西想让我带回去吗？”','还特意问家人想让他带回什么。'),('他不再急着切断联系，而是愿意在出发前确认彼此的需求','在我看来，第二次的停留多了一份对家人的牵挂')],
959:[('是不是就不会让朋友失望了呢？','是不是就不会让妈妈失望了呢？')],
960:[('那次摔倒的照片','第一次扶车练习的照片')],
961:[('盒子上画着两个小朋友一起放风筝的样子，而且绳子被解开了','盒外画着两人玩过的风筝，孩子解开了绳结'),('因为画上的风筝看起来有点旧，也许里面还夹着一张写着秘密的信纸？','那是两人一起玩过的风筝，也让我猜里面也许还夹着一张信纸。')],
965:[('我挠挠头，翻开本子，指着中间那段画着红圈的对话写道','我挠挠头，翻开本子，指着中间那段画着红圈的对话念道'),('爸爸，你饿了吗？','妈妈，你饿了吗？')],
967:[('低头调试着大提琴的松香','低头整理着大提琴和琴弓'),('窗台上堆满了未干的油画棒，色彩在玻璃上晕开成一片斑斓的晚霞。','窗台上放着几盒彩色画棒，旁边晾着几张新画，映着窗外斑斓的晚霞。')],
972:[('然后……"','然后……”'),('“因为……"','“因为……”'),('你看这里，我当时确实先买了饭，但也许是我记错了出发地点？或者是我们中间绕了远路？','你看这里，箭头已经有些模糊，暂时还核不准图书馆和食堂的先后。也许是我记错了，也许中间还绕过路。'),('先集合，随后前往食堂，途中可能经过图书馆','先在操场集合；图书馆和食堂都去过，先后顺序还要再核对')],
973:[('他并不是真的“没想好”，而是把那份期待藏在了倾听里','他起初确实没想好，却在倾听中找到了自己的快乐')],
976:[('她指着那片灰蒙蒙的空白说，“你看，这里全是蓝，像不像真正的深海？留那么多白，显得多没精神。”','她指着海报上还没涂色的空白说：“要是这里也铺上一大片蓝，像不像真正的深海？留那么多白，显得多没精神。”')],
977:[('分子小于分母，就像蛋糕切得比盘子小。','真分数的分子小于分母，它表示的数比1小。')],
978:[('那双崭新的篮球','那个崭新的篮球')],
980:[('争论不休，谁也不肯先开口','争论不休，谁也不肯先让步')],
981:[('那本《海底两万里》','那本班级原创故事集《海底奇遇》'),('借阅序号：14"','借阅序号：14”'),('确认无误后，才将它放回书架最显眼的位置。','读完一段后，我把公共书签夹回原处，准备按约归还。'),('当我合上书，看着那道修补的痕迹，心里忽然觉得温暖而踏实。','按约把书放回班级书架时，看着那道修补的痕迹，我心里忽然觉得温暖而踏实。')],
983:[('现在的我坐在明亮的教室里','现在的我坐在明亮的客厅里')],
985:[('照亮了整个山谷……"','照亮了整个山谷……”')],
990:[('大家好，我是第三组的代表……"','大家好，我是第三组的代表……”')],
991:[('半块没吃完的橡皮','半块用旧的橡皮'),('那两级台阶','那处台阶')],
994:[('作者没有直接说教','这个梗概没有直接讲道理'),('他一心只想把那座宏伟的城堡塞进盒子，嘴里念叨着“快点收好”，手里的积木哗啦啦地倒进箱底。','我想象他急着把积木收进盒子，嘴里念叨着“快点收好”，手里的积木哗啦啦地倒进箱底。'),('第一次留下的只是空荡荡的盒子，而第二次留下的是一幅画和一段共同回忆。','第一次留下的只是装好积木的盒子，而第二次还多了一幅画和一段共同回忆。')],
995:[('在整理那本略显凌乱的观察日记时，我的目光被夹在书页中间的一朵小花吸引住了。那是一株不知名的野花，花瓣边缘带着淡淡的紫晕，叶子却有些卷曲。','读到这个关于观察记录的故事梗概，我注意到了那朵还没有确定名字的花。'),('故事里的主人公并没有像其他同学那样急着去查书或问大人，而是拿起铅笔','他没有在记录里填上一个不确定的名字，而是拿起铅笔'),('或许就不会因为记错名字而被嘲笑，也能在课后真正查清楚答案','就能把当时没确认的地方留清楚，再在课后认真查资料或请教老师')],
996:[('当朋友过生日时，小主人没有找新的包装，而是拿出了这个装着树叶的盒子，又把自己平时收藏的小石头、亮晶晶的玻璃珠放进去，作为礼物送给了朋友。','后来，小主人把这个盒子送给朋友，让朋友装自己的小收藏。读到这里，我想象朋友会把小石头、亮晶晶的玻璃珠放进去，让盒子有新的用处。')],
998:[('《两个人记住的站台》\n\n','')],
999:[('今天读了一个关于画画的小故事，里面有两个孩子，一个叫阿明，一个叫小雅。阿明画了一幅画，把一只小猫藏在了画面的角落里，他正安安静静地等着小雅来看。故事里没有写他们说了什么话，但我能感觉到空气里好像绷着一根细细的线。阿明屏住呼吸的样子，让我觉得时间走得很慢，每一秒都被拉得很长。','今天读了一个关于画画的故事梗概：一个孩子安静等朋友看完自己的小画，直到朋友认出藏着的小猫。我想象他们叫阿明和小雅，也想象阿明屏住呼吸的样子。那份安静的等待，让我觉得时间走得很慢，每一秒都被拉得很长。'),('突然，小雅的眼睛亮了。','在我的想象里，小雅的眼睛忽然亮了。')],
1000:[('故事里那个孩子每天给种子浇水、松土，甚至对着泥土说话，动作那么轻柔又那么坚持。','故事里的孩子照看那粒种子许多天，终于看见了花苞。我想象他一次次俯身看盆土、留心小变化的样子，那些动作轻柔又认真。'),('也许它根本不开花，而是长成了一棵奇怪的树？','花苞以后会怎样慢慢舒展呢？'),('故事里没有给出结局','故事里没有给出花开的结果')],
}



def main():
    assert sha(INPUT)==EXPECTED; source={r['sequence']:r for r in rows(INPUT)}
    review={r['sequence']:r for r in rows(OUT/'reviews.actual50.joint.jsonl')}
    assert set(EDITS)=={s for s,r in review.items() if r['decision']=='minor'}
    dest=OUT/'local-editor27-v1';dest.mkdir(exist_ok=False);output=[]
    for seq,changes in sorted(EDITS.items()):
        r=source[seq];m=r['job']['metadata'];old=r['body_raw'];b=old;ops=[]
        for before,after in changes:
            assert b.count(before)==1,(seq,before);a=b.index(before);h=tsha(b)
            b=b[:a]+after+b[a+len(before):]
            ops.append(dict(before=before,after=after,start_in_previous_text=a,end_in_previous_text=a+len(before),before_sha256=h,after_sha256=tsha(b)))
        diff=[dict(tag=t,before_start=a,before_end=z,after_start=j,after_end=k,before=old[a:z],after=b[j:k]) for t,a,z,j,k in difflib.SequenceMatcher(None,old,b,autojunk=False).get_opcodes() if t!='equal']
        derived=''.join(b.splitlines())
        output.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],source_title=m['title'],full_original_input=r,source_input_sha256=EXPECTED,source_input_row_sha256=dig(r),source_body_raw_sha256=tsha(old),body_before_raw=old,body_after_raw=b,body_after_raw_sha256=tsha(b),derived_single_paragraph_body=derived,derived_single_paragraph_sha256=tsha(derived),question=r['question'],question_sha256=r['question_sha256'],question_unchanged=True,proposed_messages=[dict(role='user',content=r['question']),dict(role='assistant',content=derived)],editing_operations=ops,complete_character_diff=diff,full_unified_diff=''.join(difflib.unified_diff(old.splitlines(True),b.splitlines(True),fromfile='original-raw',tofile='local-editor27-v1')),semantic_bridge_not_just_punctuation=seq not in [985,990,998],editor='comprehensive_trainer',edit_identity='explicit synthetic local editorial version; not Qwen original',independent_approval=None,independent_full_body_and_question_review_required=True,body_review_pass=False,query_review_pass=False,student_codec_verified=False,original_review_decision='minor',new_parent_count=0,training_ready=False,deployment=False))
    p=dest/'bodies.actual27.candidate.jsonl'
    with p.open('x',encoding='utf8') as f:
        for r in output:f.write(canon(r)+'\n')
    write(dest/'manifest.json',dict(created_at=datetime.now().astimezone().isoformat(timespec='seconds'),source_input_sha256=EXPECTED,rows=27,source_review_sha256=sha(OUT/'reviews.actual50.joint.jsonl'),candidate_sha256=sha(p),code_sha256=sha(__import__('pathlib').Path(__file__)),all_questions_unchanged=True,independent_approval_pending=True,new_parent_count=0,training_ready=False,deployment=False))
    print(canon(dict(path=str(p),sha256=sha(p),rows=27)))
if __name__=='__main__':main()
