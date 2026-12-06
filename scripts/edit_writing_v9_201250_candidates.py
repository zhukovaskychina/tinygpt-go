"""Explicit 19 local versions; the editor cannot approve their own edits."""
from pathlib import Path
from datetime import datetime
import difflib
from review_writing_v9_201250 import INPUT,OUT,EXPECTED,rows,sha,tsha,canon,write

EDITS={
203:[('关于写生活动调整安排的告知','写生活动雨天备选安排'),('若出门前发现下雨，我们将立即启动备用方案：地点改为教室画室，内容调整为绘制室内静物，时间仍保持九点到十点。','若周六出门前下雨，我们先等老师确认是否启用备用方案。经老师确认后，地点才改在教室，画室内物件，时间仍为九点到十点。'),('请所有成员准备好纸笔，随时待命。具体是否改期，将在周六出门前由老师最终确认并通知大家。收到请回复。','请大家带好纸笔。是否启用备选安排，请以周六出门前老师的确认通知为准。')],
204:[('阳光小队','展示小队'),('特别提醒：本次任务仅限在座队员参与，若有人因故无法参加，请自行协调，切勿代替缺席者承诺或代为完成任务。','如果有人因故不能参加，请先向老师说明，再商量分工调整；不要替缺席的队员答应任务。')],
205:[('尊敬的李老师','尊敬的老师'),('我们是四年级（3）班的“纸艺小组”。为了展示我们近期制作的纸艺作品','我们是纸艺小组。为了整理近期制作的纸艺作品'),('进行作品陈列','整理纸艺作品')],
206:[('赶走背上的小疙瘩','赶走背上的痒意')],
209:[('她没说话，我也没问','她没再说话，我也没问')],
210:[('“听——"','“听——”'),('我学着他的样子趴在地上，把脚掌轻轻抬起又放下。','我也蹲下来看看鞋底，站稳后又轻轻走了两步。')],
215:[('“啦啦啦……"','“啦啦啦……”'),('身后的小明却接了句','身后的朋友却接了句'),('小明挠挠头','朋友挠挠头')],
216:[('“喵——"','“喵——”'),('“哈——"','“哈——”')],
217:[('我知道，只要根还在土里，它们明天还会长得更高。','')],
223:[('换上鞋再走两步','穿回鞋再走两步'),('我指着鞋里的小石头告诉爸爸','我指着地上的小石头告诉爸爸')],
225:[('“叮铃铃——"','“叮铃铃——”')],
228:[('钟摆是根细细的铁条，在中间晃呀晃，一下，又一下。它不急也不慢，只管自己走自己的路。我盯着那影子，看见它随着钟摆左右摇摆，把旁边花瓶的影子也扯得忽长忽短。','旧钟的声音一声接着一声传来。我坐着听，目光落到钟下的花瓶上，瓶身的影子安静地映在墙面。')],
233:[('来，把窗户打开。','来，把窗帘拉开。'),('它们在地上画着绿色的圆圈。','它们在地上画出摇晃的花纹。')],
237:[('我和同桌小雅并排站着','我和同桌并排站着'),('轮到小雅时','轮到同桌时')],
239:[('只拍到毛绒小熊的照片','只拍到自家毛绒小熊和兔子玩偶的照片')],
240:[('“呜呜，我的帽子……"','“呜呜，我的帽子……”')],
241:[('因为没有镜片，透过它看世界，眼前的字迹反而更清楚了，就像给眼睛加了一层薄薄的滤镜。','镜框里没有镜片，透过它看书，字迹仍和平时一样。它只是装扮用的纸道具。')],
247:[('小明，你的小船呢','这位同学，你的小船呢'),('小明慌忙从书包侧袋掏出作品','他慌忙从书包侧袋掏出作品')],
248:[('“这双好像干了。”爸爸伸手去够中间那双灰色的。他指尖刚触到鞋面，又缩了回来，摇摇头说：“别急，摸上去凉飕飕的，里面还潮着呢。”他放下手，目光落在空出来的那个挂钩上。那里原本挤着两双鞋，现在只剩下一道淡淡的影子，印在白色的塑料架上，像是还没完全退去的轮廓。','“这双已经干了。”爸爸先摸摸鞋面，又摸了摸鞋里，才取下中间那双灰色的。他把鞋放到一旁，目光落在空出的挂钩上。那里原先挂着这双鞋，现在只留着挂钩细长的影子，斜斜地落在白色架子上。'),('爸爸没急着取，只是轻轻拍了拍架子边缘','爸爸没急着取下剩余的两双，只是轻轻拍了拍架子边缘')],
}

def main():
    assert sha(INPUT)==EXPECTED
    source={r['sequence']:r for r in rows(INPUT)}
    reviews={r['sequence']:r for p in sorted((OUT/'receipts').glob('*.jsonl')) for r in rows(p)}
    assert len(reviews)==50 and set(EDITS)=={i for i,r in reviews.items() if r['decision']=='minor'}
    dest=OUT/'local-editor19-v1';dest.mkdir(exist_ok=False);result=[]
    for seq,changes in sorted(EDITS.items()):
        r=source[seq];before=r['body_raw'];body=before;operations=[]
        for old,new in changes:
            assert body.count(old)==1,(seq,old,body.count(old));i=body.index(old)
            operations.append(dict(before=old,after=new,start_in_previous_text=i,end_in_previous_text=i+len(old),reason='explicit local correction; independent semantic approval pending'))
            body=body[:i]+new+body[i+len(old):]
        assert body!=before
        diff=[dict(tag=t,before_start=i,before_end=j,after_start=k,after_end=l,before=before[i:j],after=body[k:l]) for t,i,j,k,l in difflib.SequenceMatcher(None,before,body,autojunk=False).get_opcodes() if t!='equal']
        derived=''.join(s.strip() for s in body.splitlines() if s.strip())
        m=r['job']['metadata']
        result.append(dict(sequence=seq,parent_document_id=m['original_work_id'],original_work_id=m['original_work_id'],candidate_id=m['original_work_id']+'-local-editor-v1',source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],source_title=m['title'],full_original_job=r['job'],source_input_sha256=EXPECTED,source_body_raw_sha256=tsha(before),body_before_raw=before,body_after_raw=body,body_after_raw_sha256=tsha(body),derived_single_paragraph_body=derived,derived_single_paragraph_sha256=tsha(derived),editing_operations=operations,complete_character_diff=diff,full_unified_diff=''.join(difflib.unified_diff(before.splitlines(keepends=True),body.splitlines(keepends=True),fromfile=m['original_work_id']+'/original-raw',tofile=m['original_work_id']+'/local-editor-v1')),semantic_bridge_not_just_punctuation=seq in [203,204,205,228,239,241,248],original_review_decision='minor',editor='comprehensive_trainer; not independent approver of this edited version',independent_approval=None,independent_fulltext_review_required=True,body_review_pass=False,student_codec_verified=False,grade_and_parent_unchanged=True,new_parent_count=0,training_ready=False,deployment=False))
    p=dest/'bodies.actual19.candidate.jsonl'
    with p.open('x',encoding='utf8') as f:
        for r in result:f.write(canon(r)+'\n')
    write(dest/'manifest.json',dict(created_at=datetime.now().astimezone().isoformat(timespec='seconds'),source_input_sha256=EXPECTED,rows=19,candidate_sha256=sha(p),editor_code_sha256=sha(Path(__file__)),all_edits_explicit=True,independent_approval_pending=True,not_new_parent_documents=True,training_ready=False,deployment=False))
    print(canon(dict(rows=19,path=str(p),sha256=sha(p))))

if __name__=='__main__':main()
