"""Archive non-editor full-read root17 current texts; no source edits or GPU."""
from pathlib import Path
from datetime import datetime
from collections import Counter
import difflib
import json
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA
from prompt_contract import TASK_LABELS

INPUT=Path('data/balanced-writing-v1/body-batch-v12/901-950-root-editor17-v1/pairs.actual17.candidate.jsonl')
EXPECTED='877bae88e33ad606ef9568521ca399e4e060787d3801327740e57ee9551cdfe4'
OUT=Path('data/balanced-writing-v1/body-batch-v12/901-950-root-editor17-independent-v1')
NOTES={
902:('accept','老师称呼无未给姓；草稿已好、待对话反馈、请回可请教时间、署名小禾7/29齐。标题请教便条为文书允许。',['老师：','请回复一个适合我请教的时间']),
903:('accept','已同意借、7/31下午四点家长陪门口领，8/2当天归还与日期7/30一致，不再提前一日式歧义。',['我将于8月2日把箱子完好归还给您']),
904:('accept','八份已收、六份归类、两份待补题、8/3前交是计划，状态清楚。全班集体表述不等额外认定每个学生全员已交。',['我们计划在8月3日前等作者补齐题目']),
908:('accept','chatter改说话声，近处队伍/水流/画与忙场满足小短文；篇幅为指导不升级不降级。',['同学们的说话声']),
909:('accept','端装菜的盆到台面，菜不直接倒台面，闭引号修；端着再端到虽重复但动作连续可读。',['把盛着金黄炒蛋和翠绿青菜的盆端到台面上','“叮铃铃——”']),
918:('accept','盆边→家人倒水→我放入浮→擦干，新增过渡显式而非伪称原稿写全；鸭喊洗澡是玩具拟人。',['我再把小鸭放进水里']),
921:('accept','门牙位置小空位而非齿上蛀洞明白，画缺口与父女/子笑有收束，不认证医学。',['门牙的位置留了一个小空位']),
923:('accept','稳桌动词搭配改桌上，缓倒停看放稳完成。源手工用水转喝水为源卡适配差异，原Q自然叙事可A，不推断水已染料等未给风险。',['我把水壶放回桌上']),
927:('accept','两愿望与位置无据因果已分开，水洼玩/摸被暖标我想象，后续没有争吵可随想象域理解不硬当读到全文事件；不等源每细节认证。',['这是梗概里已经给出的两种愿望','我想象小鸭在水洼里玩得高兴']),
928:('accept','铺叶是准备、朋友未来若来或觉重视，主体等待不倒置，动作引用是标签性转述非虚构原文台词。',['如果朋友来了，也许会觉得自己被重视']),
931:('accept','湖/河统一池，沿池路晚光、倒影、虫蛙变时清楚；柔软温暖是行路心感比喻不强判石板变材料。',['原本平静的池面','缓缓漂向池心']),
936:('accept','两行同便签并列而非挪一张搬另一行，妈妈接纳不同题名，狗落叶写小标题互交流合题。',['让两行字在便签上并排站着']),
939:('accept','绳尾珠随摆动甩起敲鼓、鼓皮振动发声，形声链清楚；不是鼓自己发声可读为需珠驱动，不与振动解释冲突。',['它们随着绳子的摆动来回甩起，拍打鼓皮，让鼓皮振动发出声音']),
944:('accept','小陶笛外形/釉/轻试短音及再练齐，闭引号已修；六孔可型号变体，不凭未列型号硬否。',['“呜——”一声短促而稚嫩的声音响了起来']),
946:('minor','晨光改朋友准备回家与夜街，晚安时间已一致；仍漏从前对白ASCII闭引号，仅此格式跟进，不自改。开头快讲完可语用调整非新硬状态失败。',['从前啊，有一只爱做梦的小熊……"','看着夜色中的街道']),
947:('accept','积木地面路线补实际地垫休息格，不再跳纸上小圈；腿酸后轻快几步可普通状态变化，不增医疗门。',['我拿来一块小地垫铺在空位上','脚步轻快地走到那块小地垫上']),
950:('accept','先拨号接通后问姨妈，电话来回与真正关心完整；姨妈留蛋糕是虚构亲情口语，不擅添储存期限推坏风险。',['电话接通后，我把听筒贴在耳边']),
}


def main():
    assert sha(INPUT)==EXPECTED
    data=rows(INPUT);assert len(data)==17 and {x['sequence'] for x in data}==set(NOTES)
    prior_path=Path('data/balanced-writing-v1/body-batch-v12/901-950-root-joint-independent-v1/reviews.actual50.joint.jsonl')
    assert sha(prior_path)=='e814b180569773626e2b137f5043cb4acc3d3b8dc6281af5a2435887402c2a1d'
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
        if seq==946:checks['pure_body_contract']=False
        result.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],decision=verdict,source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],full_actual_card_job_original_and_current_pair_read=True,full_candidate=r,source_candidate_file=str(INPUT),source_candidate_file_sha256=EXPECTED,source_candidate_line=line,source_candidate_row_sha256=dig(r),question_sha256=r['question_sha256'],raw_body_sha256=r['body_raw_sha256'],derived_body_sha256=r['derived_single_paragraph_sha256'],source_input_row_sha256=dig(s),prior_original_review_file=str(prior_path),prior_original_review_file_sha256=sha(prior_path),prior_original_review_row_sha256=dig(prior[seq]),computed_operation_offsets_and_hashes=computed,body_checks=checks,question_body_matching_supported=True,observation=note,evidence=evidence,source_card_all_details_pass=r.get('source_card_all_details_pass'),source_card_all_details_not_inferred_from_pair_accept=True,body_review_pass=verdict=='accept',independent_editorial_review_pass=verdict=='accept',reviewer='comprehensive_trainer non-editor AI full-text reviewer, not expert/blind/student evaluation',reviewed_at=now,source_metadata_reason_erratum=None,student_codec_stop_split_global_independence_exposure_pending=True,training_ready=False,deployment=False,new_parent_count=0))
    OUT.mkdir(exist_ok=False);p=OUT/'reviews.actual17.joint.jsonl'
    with p.open('x',encoding='utf-8') as f:
        for r in result:f.write(canon(r)+'\n')
    summary=dict(finished_at=now,actual_original_current_card_question_full_reviews=17,decisions=dict(Counter(x['decision'] for x in result)),remaining_minor=[946],all17_source_parent_query_raw_derived_and_operations_full_diff_SHA_verified=True,all17_evidence_exact=True,all17_six_labels_and_held640_zero=True,teacher_stop_not_content_or_new_student_codec_pass=True,reviews_sha256=sha(p),new_parent_count=0,training_ready=False,deployment=False)
    write(OUT/'summary.actual17.json',summary);print(canon(summary))

if __name__=='__main__':main()
