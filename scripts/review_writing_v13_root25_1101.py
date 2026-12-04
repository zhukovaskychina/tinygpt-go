"""Archive non-editor full-read v13_root25_1101 current texts; no source edits or GPU."""
from pathlib import Path
from datetime import datetime
from collections import Counter
import difflib
import json
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA
from prompt_contract import TASK_LABELS

INPUT=Path('data/balanced-writing-v1/body-batch-v13/1101-1150-root-editor25-v1/pairs.actual25.candidate.jsonl')
EXPECTED='bdcb284cf410eb335c9c49fd42e1cc6a3076ba988b9bf8bfa0c1ee0d5db91a6f'
OUT=Path('data/balanced-writing-v1/body-batch-v13/1101-1150-root-editor25-independent-v1')
NOTES={
1101:('accept','另一只手持尾巴与头顶兔耳可并用，叔侄比画与大耳怪属共同想象，不当动物听力知识。',['又把另一只手伸到背后']),
1103:('accept','肉软烂改一咬就散，问尝/尝后反应/问做法完整。姑姑可为同场长辈、或叙述者身份，阅读年级不等人物年龄，不凭称呼造反例。',['不过肉很烂，一咬就散']),
1104:('accept','下课铃交稿时点统一，催促/自己摆稳/后热情连贯。索剪刀后剪的取得步骤可省略，不硬认同时持两把剪刀。',['不然等会儿下课铃响了，我们都没法交']),
1105:('accept','蓝色纸飞机非纸团与飞翼/取回一致；光影先长后渐短未指定午后，不断北京午后物理必错，纸飞机声可伴轻响。',['手中的蓝色纸飞机猛地划出一道弧线']),
1108:('accept','一面全红而非一行，放桌再拍手两下，其他面仍乱保留。小目标喜悦与重新拿方块清楚。',['那一面原本杂乱的颜色，竟然全变成了红色','把魔方放在桌上，双手']),
1110:('accept','卷布笔插袋不再装课本，展开/卷起/系带对应，snugly去除。末背起可带在书包中自然省略，不认证此小包独有背带。',['摊开之前，画笔都藏在布包里','我从一边慢慢把布包卷起']),
1111:('accept','原斜头边磨钝、笔短与补星连贯，粉末明确纸擦非舔；粉笔侧槽印记为个体叙事观察，不认证各种粉笔单指按压的一般机制，也不因未写每个接触角度硬拒。',['笔头原本斜斜的边缘渐渐磨钝','我用纸巾擦去了手指上的粉末']),
1112:('accept','足球守门使用手套而非木棍，来球/扑出/轮换捡球对象连贯，不作为专业扑救动作认证。',['双手戴着守门手套']),
1114:('accept','跳绳对白闭号正确，融化末块/擦手/继续聊天有收束；惋惜后缓解可符合开放叙事，源遗憾未全消是适配差异。',['体育老师居然让我们比赛跳绳……”']),
1115:('accept','圆圈两侧而非两端，递回后看老师手里再接回，轻重矛盾已去。滚圈与人物互动合状物。',['双手握住呼啦圈的两侧','看着老师手里这个色彩明亮的圈']),
1116:('accept','先折再粘一侧，小门可掀，掀见笑脸呼应。贴纸部分未粘平可留活动角，不要求逐述每个脱胶动作。',['再把一侧用胶水贴好，做成了一扇能掀开的小门']),
1118:('accept','后并接爸爸与我线，画者归属已正；铅笔可包含彩铅，不凭没限定黑铅断红线不可能，香气线为绘画比喻非空气真有线。',['把爸爸画的线和我的线连在一起']),
1120:('accept','蜗牛与银痕、末纪念蜗牛一致，草坡再按路牌找花架完成。花瓣尺度/物种未定不加生物专家门。',['一只胖乎乎的蜗牛正慢吞吞地爬过花瓣','小黄花和蜗牛']),
1124:('accept','忙搬场面明仿佛，坐好静看白幕演员未出，节奏按动作感受非句长。也许登场更精彩仍预想，下一句结局未知未改已演。',['刚开始，我仿佛看见故事里的小朋友们动作飞快','我不确定结局会怎样']),
1126:('accept','去未给六年级3班与多加老师称呼，班刊编辑/小禾8月21、补小禾小舟两署名、正文题名不变全部实读一致；在刊登时是请求非已获准发布。',['将作者署名更正为“小禾、小舟”','小禾\n8 月 21 日']),
1130:('accept','父错怪小杰已正，先误听与后重新听全改口有因。开头推我/他摔可读为父误会推人、孩子补小杰脚滑，不强制每个争执前因全写。',['爸爸错怪小杰了']),
1135:('accept','老师误喊姥姥为不同发音词，不再同音字视觉笑话；妈妈停止孩子糗事后不在结尾比较旧糗，尊重停话题。源先询问未原样实现，孩子已明别说后直接停仍合开放题。',['把‘老师’喊成‘姥姥’','我的‘战术性下马’是不是挺有趣']),
1136:('accept','原先拿不准与后来共同认错成立，闭号已修；旋转90为具体拼图操作，云形看似斜不等给定精准斜角几何题。',['他却摆成了横着的，我有些拿不准','爷爷，这块好像……”']),
1138:('accept','橡皮仅擦磕痕旁尘而非修漆，交接握感与双色棒可读。开篇接住是倒叙铺垫，后回到同次交接，不硬数成接两次；源短段练改比赛为适配差异，未认证正式比赛交接规则。',['我用橡皮轻轻擦掉磕痕旁的灰尘']),
1140:('accept','盛饭碗放桌而非饭扣桌，萝卜玩昵称明临时虚构，星星导航非科普；洒围裙与母擦嘴可有另沾汁，不因省略所有擦处判状态错。',['妈妈把盛着热气腾腾米饭的瓷碗放在桌上']),
1143:('accept','节拍引号已闭，楼上观跳皮筋与远球声层次合题；剩糖可保留部分包装，不硬认吃过不可再剥纸。',['一二三，四五六……”']),
1145:('accept','工作人员归位装书车，父陪结账对象已明；木门可木框嵌玻璃，不从常见材质名强判不同门冲突。',['工作人员推着装满待归位图书的小车经过']),
1146:('accept','宽土路称呼统一，卸货声改仿佛回响不当眼前静筐真撞，吃饭闭号修。席中少壳与地有叶屑可以同在，不把收工等绝无任何余物。',['我仿佛还听见刚才卸货时那声轻轻的“哐当”','吃饭啦——”']),
1148:('accept','刺猬对白闭号，先旁观选故事后积极接龙完整，沙发/近旁椅动可省略摆放，不凭没写椅处拒。',['从前啊，有一只小刺猬……”']),
1149:('accept','认真字与工整相合，对奶奶非误对面朋友您，轻声读与解释认真合题；仿佛确认心意送达属比喻而非奶奶确收/已回复。',['那一行认真写下的字','我想对奶奶说的话']),
}


def main():
    assert sha(INPUT)==EXPECTED
    data=rows(INPUT);assert len(data)==25 and {x['sequence'] for x in data}==set(NOTES)
    prior_path=Path('data/balanced-writing-v1/body-batch-v13/1101-1150-root-joint-independent-v1/reviews.actual50.joint.jsonl')
    assert sha(prior_path)=='4fc973520dbc8c71569354ec34902b720c6a189002792265291e618396bcbdbf'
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
        for op in reversed(computed):
            a=op['start_in_previous_text'];assert w[a:a+len(op['after'])]==op['after'];w=w[:a]+op['before']+w[a+len(op['after']):]
        assert w==r['body_before_raw']
        assert r['original_to_current_full_diff']==''.join(difflib.unified_diff(r['body_before_raw'].splitlines(True),b.splitlines(True),fromfile='teacher original',tofile='root editorial17'))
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

        result.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],decision=verdict,source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],full_actual_current_body_question_card_and_all_old_edit_spans_read=True,unchanged_original_spans_read_once_with_current_body=True,original_full_body_not_separately_reprinted=True,full_original_forward_reverse_verified=True,full_candidate=r,source_candidate_file=str(INPUT),source_candidate_file_sha256=EXPECTED,source_candidate_line=line,source_candidate_row_sha256=dig(r),question_sha256=r['question_sha256'],raw_body_sha256=r['body_raw_sha256'],derived_body_sha256=r['derived_single_paragraph_sha256'],source_input_row_sha256=dig(s),prior_original_review_file=str(prior_path),prior_original_review_file_sha256=sha(prior_path),prior_original_review_row_sha256=dig(prior[seq]),computed_operation_offsets_and_hashes=computed,body_checks=checks,question_body_matching_supported=True,observation=note,evidence=evidence,source_card_all_details_pass=r.get('source_card_all_details_pass'),source_card_all_details_not_inferred_from_pair_accept=True,body_review_pass=verdict=='accept',independent_editorial_review_pass=verdict=='accept',reviewer='comprehensive_trainer non-editor AI full-text reviewer, not expert/blind/student evaluation',reviewed_at=now,source_metadata_reason_erratum='diff tofile root editorial17 is frozen historical helper label, not batch rowcount; actual file identity/25 rows and diff content explicitly verified',student_codec_stop_split_global_independence_exposure_pending=True,training_ready=False,deployment=False,new_parent_count=0))
    OUT.mkdir(exist_ok=False);p=OUT/'reviews.actual25.joint.jsonl'
    with p.open('x',encoding='utf-8') as f:
        for r in result:f.write(canon(r)+'\n')
    summary=dict(finished_at=now,actual_original_current_card_question_full_reviews=25,decisions=dict(Counter(x['decision'] for x in result)),remaining_minor=[],all25_source_parent_query_raw_derived_and_operations_full_diff_SHA_verified=True,all25_evidence_exact=True,all25_six_labels_and_held640_zero=True,teacher_stop_not_content_or_new_student_codec_pass=True,reviews_sha256=sha(p),new_parent_count=0,training_ready=False,deployment=False)
    write(OUT/'summary.actual25.json',summary);print(canon(summary))

if __name__=='__main__':main()
