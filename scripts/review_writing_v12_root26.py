"""Archive non-editor full-read root26 current texts; no source edits or GPU."""
from pathlib import Path
from datetime import datetime
from collections import Counter
import difflib
import json
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA
from prompt_contract import TASK_LABELS

INPUT=Path('data/balanced-writing-v1/body-batch-v12/801-850-root-editor26-v1/pairs.actual26.candidate.jsonl')
EXPECTED='877e888ae825ae149cda086f48443a759b7b4922789178c812ee435cc60e934a'
OUT=Path('data/balanced-writing-v1/body-batch-v12/801-850-root-editor26-independent-v1')
NOTES={801: ('accept', '出游者小禾与妈妈、爸爸留家，盼我回家与爸画海已不反主客；比喻帆白云普通。', ['盼着我早点回家']), 802: ('accept', '同册/不再借/感谢准备/周日下午共画请回复完整；原已有周日下午不当漏项，去未给家地点和周五截止，reason元笔误单列。', ['一本和你那本相同的画册', '这个周日下午一起画画']), 803: ('accept', '删除目标年级身份后，小禾7月16日下午三点借阅台领登记保留书、若不便回复与落款日期均齐。', ['我是小禾', '7 月 16 日下午三点']), 804: ('accept', '家长已知不是新通知，向成员提7月20九点/阅览室/原创段铅笔与署名日期完整。', ['家长们已经知道本次活动时间']), 805: ('accept', '查阅旧草稿/目录后按标题放回、添新作和交接祝愿相合，不再无据授修改旧稿的事项，称呼落款齐。', ['若需查阅', '本届班刊小组']), 806: ('accept', '小路去池塘边而非游对岸明确，姐姐蹲问与我兴奋回应为核心；乌龟呼噜为想象感受不生物oracle。', ['这样就能走到池塘边啦']), 810: ('accept', '明说把靠垫当狗后梦面包是儿童加趣玩笑，不变成真实变生物，表情停顿笑推进充分。', ['我把家里的靠垫当成一只睡着的小狗']), 812: ('accept', '本次邻孩按三楼、到三楼道别、下次我按，最新轮次/楼层清楚；两边家人陪同普通补充。', ['电梯到了三楼', '下次轮到我按']), 816: ('accept', '李小明实唱名并中文引号；同桌鸭声是声音描写未逐写他名字不等违任务，我的唱名示例完整。', ['“李——小——明——”']), 817: ('accept', '图案向上、先边角拼外框再内片出小船，背面素色和所见一致，不再反面出画。', ['先把有图案的一面朝上', '出现在拼好的画面上']), 819: ('accept', '大纸贴墙承手印、洗后回看新增颜色合题，拿颜料未逐说蘸手为普通省略不强加每步骤。', ['留在贴上墙的大白纸上']), 820: ('accept', '桌边人转、城堡空位与下次他来这里补，角色/地点改善；首访可别处见过同套拼片，不以未写前次在哪判不可能。', ['在桌边转了一圈', '下次我再来']), 823: ('accept', '借耳朵听风编叶故事/傍晚还/明天轮说，闭引号修复；耳和尾拟人为童话无现实机制门。', ['从前有一片会唱歌的叶子……”']), 824: ('minor', '我手/皂入盒已修，母说每次都少一块仍建议少一点更贴逐渐磨小的题卡，属词义精确而非新化学门，不自改。', ['每次搓完，它都会少一块']), 826: ('accept', '屋内想雪/门外想入为给定，趴/眼神/冷急已标想象猜测；后比较属于同一阅读理解域，不每句强加我猜。', ['猜它或许有点冷，有点着急']), 830: ('accept', '选另一首歌而非拿起一首、生日唱句引号已完整，试唱拍子及再唱笑符合准备人物。', ['又选了另一首', '祝你生日快乐……”']), 833: ('accept', '量杯倒清水调淡与两人选择一致，母再向父确认不反角色；家庭口味谈咸渴不当通用医疗监督。', ['拿起量杯，往锅里倒了一点点清水']), 837: ('minor', '小尺码与紧袖、领后站旁收衣已清楚；但起始教室后走廊领服，末走出教室仍宜离开领用处，统一站位，非凭遗漏断不能穿教室。', ['教室后的走廊', '走出教室时，回头望去']), 838: ('accept', '一面玻璃墙停后继续走不再尽头误读，高低植物叶景可个体参观观察，未给真种百科不扩专家核门。', ['走到一面玻璃墙旁']), 839: ('accept', '小球颠弹起落而非立半空，先擦后套清楚；蓝红胶拍可家庭器材，不强套比赛认证，网底可收球网不因未写款式判错。', ['有节奏地弹起落下', '我先抽出纸巾']), 841: ('accept', '两引号修复，慢讲同伴/等后再回应写人充分，泉水目光为比喻。', ['膝盖好疼……”', '然后我就看见一只蝴蝶……”']), 843: ('accept', '透镜看前手和池线而非看己嘴，眼周没水不称外界干燥，结束为练习不是赛事；不认证专业泳镜照护。', ['我看见自己伸向前方的手', '练习结束']), 844: ('accept', '本月圈十五→下月看→翻回本月见圈，操作对应；多年月历可百页，不凭常见月历12张硬拒，期待赏花不是现场天气推理。', ['圈出了本月的十五号', '翻回本月']), 848: ('accept', '包后大人煮熟才热气，合作结果完整。源只放米改我学全包为明确卡适配差异，最终开放题可A，不宣源卡全部槽通过。', ['等大人把粽子煮熟后']), 849: ('accept', '实际画中马邀请乐乐去谷给颜色名并画回，当前自然题配正文而非小马自做梦；保原题/原卡及source_all_details=False，不冒原生成合同全实现。', ['胆小的乐乐缩在椅子角', '乐乐拿起笔']), 850: ('accept', '家中采访父母收表时不无端回家路；毛线可此前取出省略，父亲老花镜没给年龄不臆判错误。母问对不对是另一家庭看法，不假称已向父本人核稿全部槽。', ['收好采访单时', '夕阳把桌边的影子拉得很长'])}

def main():
    assert sha(INPUT)==EXPECTED
    data=rows(INPUT);assert len(data)==26 and {x['sequence'] for x in data}==set(NOTES)
    prior_path=Path('data/balanced-writing-v1/body-batch-v12/801-850-root-joint-independent-v1/reviews.actual50.joint.jsonl')
    assert sha(prior_path)=='33070fdeba4ce428ac7199d5af2a4eadd5b5450435cb7d833f2523f7c782cb64'
    prior={x['sequence']:x for x in rows(prior_path)}
    held=json.loads(Path('data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf-8'));assert len(held)==640
    result=[];caches={};now=datetime.now().astimezone().isoformat(timespec='seconds')
    for line,r in enumerate(data,1):
        s=r['full_source_input']; b=r['body_raw'];seq=r['sequence'];m=s['job']['metadata']
        sp=Path(r['source_file']);assert sha(sp)==r['source_sha256']
        sr=next(x for x in rows(sp) if x['sequence']==seq);assert sr==s
        assert s['parent_document_id']==r['parent_document_id'] and s['body_raw']==r['body_before_raw']
        assert tsha(r['body_before_raw'])==r['body_before_raw_sha256'] and tsha(b)==r['body_raw_sha256']
        assert s['question']==r['question_before'] and tsha(r['question_before'])==r['question_before_sha256']
        qw=r['question_before']
        for qo in r['question_operations']:
            assert qw.count(qo['before'])==1;qw=qw.replace(qo['before'],qo['after'],1)
        assert qw==r['question'] and tsha(qw)==r['question_sha256']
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
        if seq==837:checks['object_and_spatial_state']=False
        if seq==824:checks['natural_language']=False
        result.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],decision=verdict,source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],full_actual_card_job_original_and_current_pair_read=True,full_candidate=r,source_candidate_file=str(INPUT),source_candidate_file_sha256=EXPECTED,source_candidate_line=line,source_candidate_row_sha256=dig(r),question_sha256=r['question_sha256'],raw_body_sha256=r['body_raw_sha256'],derived_body_sha256=r['derived_single_paragraph_sha256'],source_input_row_sha256=dig(s),prior_original_review_file=str(prior_path),prior_original_review_file_sha256=sha(prior_path),prior_original_review_row_sha256=dig(prior[seq]),computed_operation_offsets_and_hashes=computed,body_checks=checks,question_body_matching_supported=True,observation=note,evidence=evidence,source_card_all_details_pass=r.get('source_card_all_details_pass'),source_card_all_details_not_inferred_from_pair_accept=True,body_review_pass=verdict=='accept',independent_editorial_review_pass=verdict=='accept',reviewer='comprehensive_trainer non-editor AI full-text reviewer, not expert/blind/student evaluation',reviewed_at=now,source_metadata_reason_erratum=('原文和当前均有周日下午；候选reason所称漏此时间为元数据笔误，不是正文新增失败；实际只改同册、地点与截止。' if seq==802 else None),student_codec_stop_split_global_independence_exposure_pending=True,training_ready=False,deployment=False,new_parent_count=0))
    OUT.mkdir(exist_ok=False);p=OUT/'reviews.actual26.joint.jsonl'
    with p.open('x',encoding='utf-8') as f:
        for r in result:f.write(canon(r)+'\n')
    summary=dict(finished_at=now,actual_original_current_card_question_full_reviews=26,decisions=dict(Counter(x['decision'] for x in result)),remaining_minor=[824,837],all26_source_parent_query_raw_derived_and_operations_full_diff_SHA_verified=True,all26_evidence_exact=True,all26_six_labels_and_held640_zero=True,teacher_stop_not_content_or_new_student_codec_pass=True,reviews_sha256=sha(p),new_parent_count=0,training_ready=False,deployment=False)
    write(OUT/'summary.actual26.json',summary);print(canon(summary))

if __name__=='__main__':main()
