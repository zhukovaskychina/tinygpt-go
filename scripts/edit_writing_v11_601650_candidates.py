"""Explicit local candidates; edited prose awaits a different full-text reviewer."""
import difflib
from datetime import datetime
from review_writing_v11_601650 import INPUT,EXPECTED,OUT,rows,sha,tsha,dig,canon,write
EDITS={
601:[('那天我爸爸妈妈都在家','那天会有家长在家')],
602:[('尊敬的李老师：','尊敬的带队老师：'),('我是五年级（3）班的小禾。','我是同学小禾。'),('五年级（3）班 小禾','同学 小禾')],
604:[('我们是四年级（3）班的“创意绘画小组”。','我们是游戏小组。'),('2024 年 6 月 22 日','6 月 22 日')],
612:[('我负责举那面红彤彤的小队旗','我的同学负责举那面红彤彤的小队旗')],
617:[('放学时，我把书平平整整地放进桌肚里。回到家','老师让大家收好书，我把书平平整整地放进桌肚里。放学时，我又把书装进书包带回家。回到家')],
618:[('我紧紧抓着红色的班牌，跟在队伍最后面。','我跟在红色的班牌后面，走在本班的队伍里。')],
625:[('摇摇摆摆地冲向终点','摇摇摆摆地走向终点'),('它比谁都快不了','它走得不快'),('跑到终点时','走到终点时')],
634:[('哎哟喂，日头出来照山岗……"','哎哟喂，日头出来照山岗……”')],
638:[('那里永远夹着一张空白的淡黄色便签','那里常夹着一张淡黄色便签')],
639:[('刚拿到手，我就看见里面躺着一枚崭新的黑色墨囊，像颗饱满的黑豆。','刚拿到手，我就看见里面装着一枚旧墨囊。'),('直到“咔哒”一声轻响，笔帽严丝合缝地扣上。','装好后，我取下笔帽，准备写字。')],
644:[('羽毛球稳稳地落在了对面的墙上','羽毛球飞到对面，在墙边轻轻落下')],
646:[('这份心意已经稳稳地送到了','我已经把这份心意写在卡片上，托班主任转交了')],
}


def main():
    assert sha(INPUT)==EXPECTED; source={r['sequence']:r for r in rows(INPUT)}
    review={r['sequence']:r for r in rows(OUT/'reviews.actual50.joint.jsonl')}
    assert set(EDITS)=={s for s,r in review.items() if r['decision']=='minor'}
    dest=OUT/'local-editor12-v1';dest.mkdir(exist_ok=False);output=[]
    for seq,changes in sorted(EDITS.items()):
        r=source[seq];m=r['job']['metadata'];old=r['body_raw'];b=old;ops=[]
        for before,after in changes:
            assert b.count(before)==1,(seq,before);a=b.index(before);h=tsha(b)
            b=b[:a]+after+b[a+len(before):]
            ops.append(dict(before=before,after=after,start_in_previous_text=a,end_in_previous_text=a+len(before),before_sha256=h,after_sha256=tsha(b)))
        diff=[dict(tag=t,before_start=a,before_end=z,after_start=j,after_end=k,before=old[a:z],after=b[j:k]) for t,a,z,j,k in difflib.SequenceMatcher(None,old,b,autojunk=False).get_opcodes() if t!='equal']
        derived=''.join(b.splitlines())
        output.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],source_title=m['title'],full_original_input=r,source_input_sha256=EXPECTED,source_input_row_sha256=dig(r),source_body_raw_sha256=tsha(old),body_before_raw=old,body_after_raw=b,body_after_raw_sha256=tsha(b),derived_single_paragraph_body=derived,derived_single_paragraph_sha256=tsha(derived),question=r['question'],question_sha256=r['question_sha256'],question_unchanged=True,proposed_messages=[dict(role='user',content=r['question']),dict(role='assistant',content=derived)],editing_operations=ops,complete_character_diff=diff,full_unified_diff=''.join(difflib.unified_diff(old.splitlines(True),b.splitlines(True),fromfile='original-raw',tofile='local-editor12-v1')),semantic_bridge_not_just_punctuation=seq in [612,617,618,639,646],editor='comprehensive_trainer',edit_identity='explicit synthetic local editorial version; not Qwen original',independent_approval=None,independent_full_body_and_question_review_required=True,body_review_pass=False,query_review_pass=False,student_codec_verified=False,original_review_decision='minor',new_parent_count=0,training_ready=False,deployment=False))
    p=dest/'bodies.actual12.candidate.jsonl'
    with p.open('x',encoding='utf8') as f:
        for r in output:f.write(canon(r)+'\n')
    write(dest/'manifest.json',dict(created_at=datetime.now().astimezone().isoformat(timespec='seconds'),source_input_sha256=EXPECTED,rows=12,source_review_sha256=sha(OUT/'reviews.actual50.joint.jsonl'),candidate_sha256=sha(p),code_sha256=sha(__import__('pathlib').Path(__file__)),all_questions_unchanged=True,independent_approval_pending=True,new_parent_count=0,training_ready=False,deployment=False))
    print(canon(dict(path=str(p),sha256=sha(p),rows=12)))
if __name__=='__main__':main()
