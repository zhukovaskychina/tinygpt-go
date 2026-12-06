"""Thirteen explicit local candidates; editor cannot approve the edited prose."""
from datetime import datetime
from pathlib import Path
import difflib
from review_writing_v10_401450 import rows,INPUT,OUT,EXPECTED,sha,tsha,canon,write
EDITS={
402:[('昨天我忘记带钥匙，把弟弟一个人留在了家里。多亏您热心帮忙，一直照看弟弟，让他玩得开心又安全。等妈妈回来把弟弟接走后，我才松了一口气。','昨天弟弟忘记带钥匙，多亏您热心帮忙，一直照看他，让他安心等妈妈回来。等妈妈回来把弟弟接回后，我才松了一口气。'),('对我的照顾','对弟弟的照顾'),('2024 年 6 月 10 日','6 月 10 日')],
404:[('我是五年级的小读者小禾。','我是小读者小禾。')],
405:[('6 月 22 日（星期六）','6 月 22 日')],
409:[('稳稳递给我','稳稳递给老师，让老师端走')],
415:[('“叮铃铃——"','“叮铃铃——”')],
425:[('轮到我给妈妈拍特写时，我才发现她正眯着眼看屏幕，自己却站在树影下没入镜。我悄悄把相机递给爸爸，','我凑过去看刚拍好的合照，才发现少了妈妈。她还站在树影下看屏幕。我接过相机递给爸爸，')],
428:[('有一次，我觉得缸有点远，就轻轻把它往自己这边挪了挪，还顺手把底下的橡胶垫子推近了一些。外公转过头，笑着拍了拍我的头：“好，这样手就不容易凉了。”','有一次，我把橡胶缸垫移到外公手边。他把茶缸放稳后，笑着拍了拍我的头：“好，拿着顺手多了。”')],
429:[('锅肚圆滚滚的，摸上去凉凉的，表面并不像新买的瓷器那样光滑，反而布满了细细密密的小气孔，那是它吸水的“呼吸口”。','锅肚圆滚滚的，表面并不像新买的瓷器那样光滑，能看见细细的纹理。'),('“咕嘟——"','“咕嘟——”'),('锅盖上的小钮是深褐色的，圆圆的，握在手里很稳。','锅盖上的小钮是深褐色的，圆圆的。妈妈刚才隔着布握住它，才揭开了锅盖。')],
434:[('家里的得留新鲜的，你的……"','家里的得留新鲜的，你的……”')],
441:[('看砝码在秤盘里轻轻晃动，直到指针稳稳停在刻度上','看摊主移动秤砣，直到提起的秤杆平衡了')],
442:[('藤蔓上挂着还没长开的卷心菜，像一个个裹着绿被的小娃娃，正懒洋洋地晒着太阳。','几根藤蔓顺着细杆向上伸，卷须绕在杆旁，嫩叶在阳光下舒展开来。')],
444:[('这是你睡着前最后一场大雪的样子。','这是你冬眠时，我见过的一场大雪的样子。'),('上面用炭笔涂满了厚厚的白','上面用炭笔勾出了积雪的轮廓')],
449:[('阿明果然没带球，而是抱着一捆彩色的跳绳来了。','阿明果然把球和一捆彩色的跳绳都带来了。'),('阿明立刻把球递给我，自己却跑到树荫下，招呼几个想踢球的同学','阿明抱起球，招呼几个想踢球的同学')],
}

def main():
    assert sha(INPUT)==EXPECTED;source={r['sequence']:r for r in rows(INPUT)}
    reviews={r['sequence']:r for p in (OUT/'receipts').glob('*.jsonl') for r in rows(p)}
    assert len(reviews)==50 and set(EDITS)=={s for s,r in reviews.items() if r['decision']=='minor'}
    dest=OUT/'local-editor13-v1';dest.mkdir(exist_ok=False);output=[]
    for seq,edits in sorted(EDITS.items()):
        i=source[seq];m=i['job']['metadata'];old=i['body_raw'];body=old;ops=[]
        for before,after in edits:
            assert body.count(before)==1,(seq,before)
            a=body.index(before);prior=tsha(body)
            body=body[:a]+after+body[a+len(before):]
            ops.append(dict(before=before,after=after,start_in_previous_text=a,end_in_previous_text=a+len(before),before_sha256=prior,after_sha256=tsha(body),reason='explicit local editorial correction; no independent approval'))
        diff=[dict(tag=t,before_start=a,before_end=z,after_start=j,after_end=k,before=old[a:z],after=body[j:k]) for t,a,z,j,k in difflib.SequenceMatcher(None,old,body,autojunk=False).get_opcodes() if t!='equal']
        output.append(dict(sequence=seq,parent_document_id=m['original_work_id'],original_work_id=m['original_work_id'],candidate_id=m['original_work_id']+'-local-editor-v1',source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],source_title=m['title'],full_original_job=i['job'],source_input_sha256=EXPECTED,source_body_raw_sha256=tsha(old),body_before_raw=old,body_after_raw=body,body_after_raw_sha256=tsha(body),editing_operations=ops,complete_character_diff=diff,full_unified_diff=''.join(difflib.unified_diff(old.splitlines(True),body.splitlines(True),fromfile='original-raw',tofile='local-editor-v1')),semantic_bridge_not_just_punctuation=seq in [402,409,425,428,429,441,442,444,449],original_review_decision='minor',editor='comprehensive_trainer; cannot independently approve this edited version',independent_approval=None,independent_fulltext_review_required=True,body_review_pass=False,student_codec_verified=False,grade_and_parent_unchanged=True,new_parent_count=0,training_ready=False,deployment=False))
    p=dest/'bodies.actual13.candidate.jsonl'
    with p.open('x',encoding='utf8') as f:
        for r in output:f.write(canon(r)+'\n')
    write(dest/'manifest.json',dict(created_at=datetime.now().astimezone().isoformat(timespec='seconds'),source_input_sha256=EXPECTED,rows=13,candidate_sha256=sha(p),editor_code_sha256=sha(Path(__file__)),all_edits_explicit=True,independent_approval_pending=True,new_parent_count=0,training_ready=False,deployment=False))
    print(canon(dict(path=str(p),sha256=sha(p),rows=13)))
if __name__=='__main__':main()
