"""Archive non-editor full-read root20 current texts; no source edits or GPU."""
from pathlib import Path
from datetime import datetime
from collections import Counter
import difflib
import json
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA
from prompt_contract import TASK_LABELS

INPUT=Path('data/balanced-writing-v1/body-batch-v11/701-750-root-editor20-v1/pairs.actual20.candidate.jsonl')
EXPECTED='be63326f373f4fefa6419844b48d910f696e574643161491280b18916e18f145'
OUT=Path('data/balanced-writing-v1/body-batch-v11/701-750-root-editor20-independent-v1')
NOTES={
703:('accept','班号/年份删后与申请字段一致；试读修改及请回复未变，不把额外简单玩法介绍误当已经采用。',['我是小禾','7 月 7 日']),
705:('accept','年月仅保题设月日，班刊与课间回忆、将搬城及父母允许条件通信和祝愿全，非已搬走。',['我们将要离开这座熟悉的城市','如果爸爸妈妈允许']),
712:('accept','背后藏左指、爸爸猜右、揭左、再由我猜父，角色与猜错目标一致；洗手普通省略不要求逐次打肥皂。',['原来是左手呀','轮到我猜啦']),
717:('accept','前面试结到把围裙转回身前穿正再理背带，动作说明清楚；不是人转身就等于衣物转。',['然后把围裙转回身前穿正']),
719:('accept','看椅背图案找到小鱼椅、坐椅问好再听游戏，清楚化合理；不声称原角落贴纸证明物理不可能。',['眼睛看着椅背上的图案','坐到椅子上']),
720:('accept','身旁包挪腿边才腾空，共看书认识人；最后交友感受不当留座必交友的规则oracle。',['挪到自己腿边','翻开书页']),
721:('accept','落脚边后改捡起再回扔，触感/色针脚/父陪/布袋收尾可读。源卡轻抛仍写高抛用力，单列改编不称全部槽通过；最终题没硬给轻抛规则，不造额外安全门。',['小明弯腰捡起后用力扔回','轻轻塞进自己的小布袋里']),
724:('accept','稀疏叶枝到鸟摆叶帽、向朋友问好、叶仍留枝一致；树转圈/长戴帽是童话不按现实植物定律拒。',['枝头稀疏的几片叶子','依然稳稳地戴在小树头上']),
727:('accept','画桌/歇脚的不同需要为给定核心，云朵流水明标读者想象，不冒全文原句；轮用保留、石头量词修正。G2是阅读目标不机械长度门。',['我想象小兔在上面画云朵','梗概并没有写出','这块小小的石头']),
728:('accept','留门缝为更好听招呼的个人选择，关门不易听并非感情必断；线/门缝为修辞不是物理心意传输。',['小鼠也许不容易听清','心里的惦记不会因此消失']),
730:('accept','楼梯→操场→门外路线连续，装球器材筐非拆篮球框；场景声人物视野完整。',['走下楼梯，经过操场时','装着篮球的器材筐']),
734:('accept','阿明草帽侠、给我的另一画取开心果、各自在自己的纸写画，双角色/双画清楚；蝴蝶结与笑声可开放虚构。',['我给自己画的另一张小人像','在自己的画纸上写下“开心果”']),
736:('minor','排队书改准备借已清楚；但当前首段仍“靠窗的长桌上，几个同学正排着队”，空间介词易读为站桌面，建议上→旁，不自改。',['靠窗的长桌上，几个同学正排着队']),
737:('accept','先由我说担心语速/停顿再朋友按记录回应，安静陪伴到自愿开口链清楚；朋友谈观众可读作对表达效果提醒而非声称已赛完。',['终于先开了口','我最怕一紧张就越说越快']),
738:('accept','改为比图中叶缘并未给未核原因，最后仍未知留问题；黑板到纸条可抄写省略，工整黑板和纸条歪字不硬判同一载体必矛盾。',['我们先比一比图里的叶缘','最后我们没查到完全一样的叶子']),
739:('accept','慢折、观察角、等我完成表达耐心，年轻同学语体修改可接受；不反证儿童笑时绝不可能有眼角纹，不认证完整折船教程。',['耐心地看着我，没有催促','直到我也露出了笑容']),
741:('accept','腕带由爸爸编也明父亲送，奶奶父母共同同行不互斥；颜色/摊位与交谈写景成立。',['爸爸在一旁示范怎么把绳子打结','这是爸爸亲手给你做的礼物']),
742:('minor','轻塑料和同伴回抛修复；末“明天还要和它们一起玩呢”只有单飞盘与小明混指，宜“明天还要和小明一起玩飞盘呢”明确，非体育动作/安全新门。',['他调整好手势，又把飞盘轻轻抛了回来','明天还要和它们一起玩呢']),
744:('accept','我以为没人见与父后实际见可共存，补勺到父亲反馈角色一致。汤圆夹取为普通饮食动作，未写垫子另列源卡覆盖，不由题文A宣全部槽。',['我以为大家都没注意','刚才发现漏了勺子还那么快补上']),
748:('accept','铃声刚响、阿土身旁，童话移动桌/发光蘑菇/擦错铅笔开放展开，分享与共画有收束。',['学校的上课铃刚响','对身旁的阿土说']),
}

def main():
    assert sha(INPUT)==EXPECTED
    data=rows(INPUT);assert len(data)==20 and {x['sequence'] for x in data}==set(NOTES)
    prior_path=Path('data/balanced-writing-v1/body-batch-v11/701-750-root-joint-independent-v1/reviews.actual50.joint.jsonl')
    assert sha(prior_path)=='8b3d00687cfdcc14ddb705dbe3b4e688bc9be6dcf1b3b078415172c26014fa02'
    prior={x['sequence']:x for x in rows(prior_path)}
    held=json.loads(Path('data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf-8'));assert len(held)==640
    result=[];caches={};now=datetime.now().astimezone().isoformat(timespec='seconds')
    for line,r in enumerate(data,1):
        s=r['full_source_input']; b=r['body_raw'];seq=r['sequence'];m=s['job']['metadata']
        sp=Path(r['source_file']);assert sha(sp)==r['source_sha256']
        sr=next(x for x in rows(sp) if x['sequence']==seq);assert sr==s
        assert s['parent_document_id']==r['parent_document_id'] and s['body_raw']==r['body_before_raw']
        assert tsha(r['body_before_raw'])==r['body_before_raw_sha256'] and tsha(b)==r['body_raw_sha256']
        assert s['question']==r['question'] and tsha(r['question'])==r['question_sha256']
        assert ''.join(b.splitlines())==r['derived_single_paragraph_body'] and tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
        computed=[];w=r['body_before_raw']
        for op in r['operations']:
            assert w.count(op['before'])==1
            a=w.index(op['before']);h=tsha(w);w=w[:a]+op['after']+w[a+len(op['before']):]
            computed.append(dict(before=op['before'],after=op['after'],start_in_previous_text=a,before_sha256=h,after_sha256=tsha(w)))
        assert w==b
        assert r['original_to_current_full_diff']==''.join(difflib.unified_diff(r['body_before_raw'].splitlines(True),b.splitlines(True),fromfile='teacher original',tofile='root editorial candidate'))
        for kind,key in [('raw','job_id'),('jobs','id')]:
            p=Path(s['source_'+kind+'_file']);assert sha(p)==s['source_'+kind+'_file_sha256']
            if str(p) not in caches:caches[str(p)]={x[key]:x for x in rows(p)}
            assert caches[str(p)][s['job']['id']]==s['raw' if kind=='raw' else 'job']
        assert dig(s['job'])==s['raw']['job_sha256'] and s['raw']['raw_text']==r['body_before_raw']
        assert not any(t in b or t in r['question'] for t in TASK_LABELS)
        assert not any(n in b or n in r['question'] for n in held)
        assert s['raw']['finish_reason']=='eos' and s['raw']['observed_stop_token_id'] in s['raw']['effective_eos_token_ids']
        qp=Path(s['source_question_file']);assert sha(qp)==s['source_question_file_sha256']
        assert next(x for x in rows(qp) if x['parent_document_id']==r['parent_document_id'])==s['full_proposed_question_record']
        verdict,note,quotes=NOTES[seq];evidence=[]
        for q in quotes:
            a=b.index(q);evidence.append(dict(quote=q,start=a,end=a+len(q)))
        checks={k:True for k in CRITERIA}
        if seq==736:checks['object_and_spatial_state']=False
        if seq==742:checks['natural_language']=False
        result.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],decision=verdict,source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],full_actual_card_job_original_and_current_pair_read=True,full_candidate=r,source_candidate_file=str(INPUT),source_candidate_file_sha256=EXPECTED,source_candidate_line=line,source_candidate_row_sha256=dig(r),question_sha256=r['question_sha256'],raw_body_sha256=r['body_raw_sha256'],derived_body_sha256=r['derived_single_paragraph_sha256'],source_input_row_sha256=dig(s),prior_original_review_file=str(prior_path),prior_original_review_file_sha256=sha(prior_path),prior_original_review_row_sha256=dig(prior[seq]),computed_operation_offsets_and_hashes=computed,body_checks=checks,question_body_matching_supported=True,observation=note,evidence=evidence,source_card_all_details_pass=False if seq in [721,744] else None,source_card_all_details_not_inferred_from_pair_accept=True,body_review_pass=verdict=='accept',independent_editorial_review_pass=verdict=='accept',reviewer='comprehensive_trainer non-editor AI full-text reviewer, not expert/blind/student evaluation',reviewed_at=now,student_codec_stop_split_global_independence_exposure_pending=True,training_ready=False,deployment=False,new_parent_count=0))
    OUT.mkdir(exist_ok=False);p=OUT/'reviews.actual20.joint.jsonl'
    with p.open('x',encoding='utf-8') as f:
        for r in result:f.write(canon(r)+'\n')
    summary=dict(finished_at=now,actual_original_current_card_question_full_reviews=20,decisions=dict(Counter(x['decision'] for x in result)),remaining_minor=[736,742],all20_source_parent_query_raw_derived_and_operations_full_diff_SHA_verified=True,all20_evidence_exact=True,all20_six_labels_and_held640_zero=True,teacher_stop_not_content_or_new_student_codec_pass=True,reviews_sha256=sha(p),new_parent_count=0,training_ready=False,deployment=False)
    write(OUT/'summary.actual20.json',summary);print(canon(summary))

if __name__=='__main__':main()
