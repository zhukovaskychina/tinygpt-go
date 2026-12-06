"""Explicit local candidates; edited prose awaits a different full-text reviewer."""
import difflib
from datetime import datetime
from review_writing_v10_501550 import INPUT,EXPECTED,OUT,rows,sha,tsha,dig,canon,write
EDITS={
502:[('6 月 14 日（星期一）','6 月 14 日')],
504:[('我是六年级（3）班的“故事小组”。','我们是本班的故事小组。'),('在班级活动室举办一场“六年级原创故事分享会”','在活动室举办一场本班原创故事分享会'),('6 月 25 日（周四）','6 月 25 日'),('活动地点：班级活动室。','活动地点：活动室。'),('故事小组\n六年级（3）班\n2024 年 6 月 20 日','故事小组\n6 月 20 日')],
505:[('我们五年级学生的文明风采','小组成员的文明风采')],
508:[('我摇摇头，又点点头。','我指着鞋后跟说：“走路时这里磨脚。”'),('明天下午三点，来这儿取，保证跟得正。','明天下午三点，来这儿取。我先检查鞋跟，再慢慢修。'),('系好口，递给我爸爸。','系好口，放到身后的待修架上。')],
512:[('装满东西的空篮子','空篮子')],
517:[('我也在旁边学着妈妈的样子','我也在旁边学着弟弟的样子')],
519:[('“叮铃铃——"','“叮铃铃——”')],
520:[('“喂——"','“喂——”')],
521:[('老板说这是正常的，因为纸太薄了。','我把擦过的地方和旁边没擦的笔迹比了比，灰色已经浅了许多。'),('觉得这块橡皮擦得真干净','觉得这块橡皮能把笔迹擦浅')],
528:[('开头它“不着急”是因为它在观察，而结尾它从容地吃东西，正好证明了它的准备充分。','看到储藏篮，我才明白，它不急着找食物，是因为早已存好了果子。结尾的从容，正好照应了开头的安静。')],
530:[('推开那扇漆成深绿的木门，一股','我和妈妈走到街角的小报亭前，一股'),('刚到的晚报','刚到的报纸')],
531:[('“想不起来了……"','“想不起来了……”')],
532:[('“哗啦——"','“哗啦——”')],
536:[('在秤钩上滑来滑去的小铁块——秤砣','沿着秤杆移来移去的小铁块——秤砣'),('爷爷，为什么秤砣要这么轻呢？','爷爷，为什么称东西时要移动秤砣呢？'),('你看，它虽小，却压得住千斤重担。做人也一样，心里有分量，做事才踏实。','称东西时，要慢慢移动秤砣，让提起的秤杆平衡，再看秤砣所在的刻度。你看，这里是秤盘，这一边挂着秤砣。')],
538:[('铁门落锁的声音','木门落锁的声音')],
544:[('我盯着那幅巨大的山水图，只觉得满纸都是蓝绿的颜色','我盯着布面上那幅巨大的山水图，只觉得画面上都是蓝绿的颜色'),('我摇摇头，又点点头，不知道该怎么形容。伯母没急着走开，反而侧过身，对着旁边正在拍照的阿姨轻声说道：“这孩子觉得这里的青绿色最特别，像夏天刚长出的嫩草。”她说完，又转过头冲我眨眨眼，“阿姨说你的眼光很独特，比只看热闹的人厉害多了。”','我指着山脚一片青绿色说：“我最喜欢这里，像夏天刚长出的嫩草。”伯母侧过身，对着旁边正在拍照的阿姨轻声转述：“这孩子喜欢这一片青绿，觉得像嫩草。”她说完，又转过头对我笑：“我也喜欢这一处，颜色很清新。”'),('我也跟着小声说了句喜欢那个角落。','我听她说完，又指了指自己喜欢的那片花纹。')],
547:[('连一片树叶都舍不得留下','连一片自己带来的包装纸也没有留下')],
549:[('妈妈摇摇头，有些不好意思','妈妈点点头，有些不好意思')],
}

def main():
    assert sha(INPUT)==EXPECTED; source={r['sequence']:r for r in rows(INPUT)}
    review={r['sequence']:r for r in rows(OUT/'reviews.actual50.joint.jsonl')}
    assert set(EDITS)=={s for s,r in review.items() if r['decision']=='minor'}
    dest=OUT/'local-editor18-v1';dest.mkdir(exist_ok=False);output=[]
    for seq,changes in sorted(EDITS.items()):
        r=source[seq];m=r['job']['metadata'];old=r['body_raw'];b=old;ops=[]
        for before,after in changes:
            assert b.count(before)==1,(seq,before);a=b.index(before);h=tsha(b)
            b=b[:a]+after+b[a+len(before):]
            ops.append(dict(before=before,after=after,start_in_previous_text=a,end_in_previous_text=a+len(before),before_sha256=h,after_sha256=tsha(b)))
        diff=[dict(tag=t,before_start=a,before_end=z,after_start=j,after_end=k,before=old[a:z],after=b[j:k]) for t,a,z,j,k in difflib.SequenceMatcher(None,old,b,autojunk=False).get_opcodes() if t!='equal']
        derived=''.join(b.splitlines())
        output.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],source_title=m['title'],full_original_input=r,source_input_sha256=EXPECTED,source_input_row_sha256=dig(r),source_body_raw_sha256=tsha(old),body_before_raw=old,body_after_raw=b,body_after_raw_sha256=tsha(b),derived_single_paragraph_body=derived,derived_single_paragraph_sha256=tsha(derived),question=r['question'],question_sha256=r['question_sha256'],question_unchanged=True,proposed_messages=[dict(role='user',content=r['question']),dict(role='assistant',content=derived)],editing_operations=ops,complete_character_diff=diff,full_unified_diff=''.join(difflib.unified_diff(old.splitlines(True),b.splitlines(True),fromfile='original-raw',tofile='local-editor18-v1')),semantic_bridge_not_just_punctuation=seq in [508,521,528,530,536,544,549],editor='comprehensive_trainer',edit_identity='explicit synthetic local editorial version; not Qwen original',independent_approval=None,independent_full_body_and_question_review_required=True,body_review_pass=False,query_review_pass=False,student_codec_verified=False,original_review_decision='minor',new_parent_count=0,training_ready=False,deployment=False))
    p=dest/'bodies.actual18.candidate.jsonl'
    with p.open('x',encoding='utf8') as f:
        for r in output:f.write(canon(r)+'\n')
    write(dest/'manifest.json',dict(created_at=datetime.now().astimezone().isoformat(timespec='seconds'),source_input_sha256=EXPECTED,rows=18,source_review_sha256=sha(OUT/'reviews.actual50.joint.jsonl'),candidate_sha256=sha(p),code_sha256=sha(__import__('pathlib').Path(__file__)),all_questions_unchanged=True,independent_approval_pending=True,new_parent_count=0,training_ready=False,deployment=False))
    print(canon(dict(path=str(p),sha256=sha(p),rows=18)))
if __name__=='__main__':main()
