"""Full-text non-editor review of root's 24 edits and one query-only followup."""
from pathlib import Path
from datetime import datetime
import json,difflib
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA
from review_writing_v10_501550 import PAIR_CRITERIA
from prompt_contract import TASK_LABELS
BASE=Path('data/balanced-writing-v1/body-batch-v10')
INPUT=BASE/'551-600-root-editor24-v1/pairs.actual24.candidate.jsonl'
EXPECTED='43bb1260980bfcdc605ddccc008dbb106aa3478f28519ffcea938b9ecf8c25f7'
QUERY=INPUT.parent/'query597.actual1.candidate.jsonl'
QSHA='bd5f38c23983c10bd14c8451440a2622c14a360b1a10fa03326a076143050b33'
ORIGINAL=BASE/'501-600-paired-review-input-v1/last50.paired-review.input.jsonl'
OSHA='8b73fa4c723c2933cbe1510d01a0b114dc80bef63bf5e00cdeedb56fc69c13bb'
PRIOR=BASE/'551-600-root-joint-independent-v1/reviews.actual50.joint.jsonl'
PSHA='b6333c3d934f75719a4251db9c32a7fb7af534fc76fcb09d57f9de51dd5db685'
OUT=BASE/'551-600-root-editor24-independent-v1'
NOTES={
551:('豆子改芝麻粒，炒芝麻捣碎、停揉手、外婆接着捣撒进熟汤圆与感受完整；黑雪是比喻，不把协作尾句亲手理解为外婆绝没帮忙。',['那些黑亮的芝麻粒慢慢裂开','外婆笑着接过木杵'],''),
553:('删除短发反而看不清的因果，保留想不太短又挡脸，魔法剪到合意长度、鸟取叶丝扫净收工，童话内闭合。',['我不想剪得太短','花园里的理发店今天也圆满收工啦'],''),
554:('鼹鼠已到地上看阳光，尾句永远看不到改为坐地下看不到，地点/时态一致；画照亮心境不是声称地下自发光现实科普。',['虽然坐在地下客厅里看不到真正的太阳'],''),
563:('试穿主语明确姨妈自己，脱衣后再剪再试，不把我的尺寸转成姨妈尺寸；留料可做小袋仍是计划。',['姨妈把衬衣穿上身，招手让我在旁边看','正好能缝个零钱袋'],'卡先试后记位置，原稿先剪再试仍保留；不把题文A当所有卡步骤严格复现。'),
568:('吊兰单枝必活改走茎小苗且需照顾，花市上下声色和离开完整；无全物种/必活养护断言，赠苗是允许虚构。',['剪下一棵连着走茎的小苗','带回家还要用心照顾'],'实际核UW-Madison Extension 55/60/77–78行，支持长茎小苗及繁殖；不将本故事当养护操作认证。'),
569:('窗外观看不再忽然换阳台，开门麦香飘窗边联通内外晨景；给爷爷的吐司可为熟悉作坊的虚构家庭安排。',['瞬间飘到我们站着的窗边'],''),
571:('盛满桶仍去提水改提桶准备取水，雪后院由静到晨忙的空间声响一致，不要求明写每一步水位。',['他提着铁桶，准备去井边取水'],''),
572:('衣柜门与入户门混称改入户木门，双手背后转明确扶门让道；先询问再帮、家具入屋后撤手的核心顺序一致。',['她伸手扶住门','李婶站稳脚步，扶着门让出通道'],''),
576:('叶背泛白限定为当时观察，去掉露水专属因果；空白提醒以后别漏当日观察，不是事后猜补。晴天气栏可在出门时另观，不等于没看菜便没看天气。',['那是我当时亲眼看到的样子','提醒自己以后别漏掉当天的观察'],''),
577:('生硬英语改许多代以前，句中似乎和工匠温度为怀想；近窗土墙石磨到远坡的空间写景成立，不认证具体建筑年代。',['似乎藏着许多代以前工匠手掌的温度'],''),
578:('样片不涩/待加工有刺对应清楚，手刨推的对象改刨子；观察再比较慢示范表现经验分享，不把人物从不直接告诉夸张句当所有教学规则。',['对，样片没那么涩','力气用在推刨子上'],'源卡打磨在原稿转手刨演示，记录为源过程适配，非原卡逐槽重现；题文师傅教新人主线仍成立。'),
579:('喷嚏之后席瞬变凉改我感到竹条凉，凉席拟老友不当医学/物理机制；铺席夏夜阅读和收卷记忆呼应，未给具体视力/照度标准不另设门。',['我又感到了身下竹条的凉意'],''),
580:('学校门口换回家门，已有自己一把加另两把明确三把；结尾放伞套而非同伞再放一次，空位改观察用途而不冒称设计师意图。',['三把伞并排站着','我把雨伞套放进空位'],'源卡内有晾干伞，原稿我这把带雨气仍保留，题文家用伞篓状物可成立，不认证全卡干湿设定原样复现。'),
581:('黄瓜袋最轻因为籽最小的比较断言删去，留明确下次播种一袋；木匣格袋纹理与季节期待写物成立，次年醒来是叙述希望不验种子全部出芽。',['这袋留给下次播种用'],''),
584:('整齐让风进不去才火旺改取用方便不挡路，码轻柴、家人搬大段、扫出通道题意明确；严实棉袄是外观比喻，不当燃烧通风法。',['摆得齐整了，取用方便，也不挡路'],''),
585:('落山前再披与明早约定冲突改明日日出前，织云披晨谷、太阳高收起和明早约定一致；云丝属性属原创魔法非现实材料科学。',['等明天太阳升起前，我再把它披回来'],''),
589:('信从老林窗边飞到小雅桌左、回信实际送回再知送达，魔法传递和反馈闭合；写时空送信不作真实快递能力。',['停在书桌左侧','读到回信，老林知道'],''),
591:('只修中文引号，家人选菜黑板长菜名、做晚饭后字淡去组成完整童话；目标G5不代表厨师一定五年级，不新加厨房许可门。',['“那……”我试探着问','西红柿炒鸡蛋'],''),
593:('两段问候都明确标读者想象并移除少年确定身份，解释中希望到懂得仍位于想象的两句作用域；不要求每句重复也许、不把简短原创梗概当禁止展开的封闭世界。',['我试着为第一次问候想象一句话','这两句想象中的话'],'核心两时问候和时间联系保留，茶句不是冒称已提供原文。'),
595:('伪称作者逐字描写改读者仿佛看到，赶路紧与停后鸟鸣慢对照有实际梗概依据；蹄声等为一致的想象展开，结尾仍不知以后习惯。',['我仿佛看见他的目光落在一条灰扑扑的小路上'],''),
596:('新增浇后盆土气味完成题中住处气味联想，薄荷根本一直被照顾，删去无据枯萎/更茂盛；绿萝去公园想法是童年联想非推广养护。',['总能闻到湿润盆土的气味','少年一直照顾着薄荷'],''),
598:('尾段不再把船已看见又终究出现在视野当确定未来；保停在等待的原结局，陪女孩是阅读共情非现实读者突然进入故事。',['多久才能靠岸，故事没有告诉我','我愿意陪着女孩，再耐心地等一会儿'],''),
599:('把喜欢新家具还给现实读者而非强改故事人物，生活比照用新笔、收旧笔两个清晰物件状态；刻痕深会否消失是问题非因果科学断言。',['我想起自己对新家具的喜欢','用新钢笔写字，把旧钢笔擦干净'],''),
600:('掰种改分种，园丁分与邻居种为既有两动作；芽明确以后想象和if，不伪称已长出。分土小题是迁居土地意象，不强当实际分土地事件。',['小心翼翼地分成几份','如果以后种子在新院子里破土而出'],''),
597:('新题改推荐夹名字进日常账本，实际正文通篇即推荐此举，没写反复翻看不再被题面硬要求；以前可能与生活同桌联想分别为感想，未把现实读者认成故事妇人。',['把这张纸夹进了她每天用来记柴米油盐的账本里','以前，她的名字可能只是别人账本上的一笔数字'],'原卡反复翻看动作未出现，本次只是改问题适配现文，不宣称源卡全部动作满足。'),
}

def main():
    assert sha(INPUT)==EXPECTED and sha(QUERY)==QSHA and sha(ORIGINAL)==OSHA and sha(PRIOR)==PSHA
    original={r['sequence']:r for r in rows(ORIGINAL)};prior={r['sequence']:r for r in rows(PRIOR)}
    data=rows(INPUT);qrow=rows(QUERY)[0];assert len(data)==24 and qrow['sequence']==597 and set(NOTES)=={r['sequence'] for r in data}|{597}
    held=json.loads(Path('data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf8'))
    file_hashes={};edited=[]
    for r in data:
        s=original[r['sequence']];assert r['source_input_sha256']==OSHA and Path(r['source_input_file'])==ORIGINAL
        assert r['parent_document_id']==s['parent_document_id'] and r['source_job']==s['job'] and r['source_card']==s['job']['metadata']['content_brief']
        assert r['source_body_raw']==s['body_raw'] and r['source_body_sha256']==tsha(s['body_raw'])
        assert r['question']==s['question'] and r['question_sha256']==s['question_sha256']
        b=s['body_raw']
        for op in r['operations']:
            assert tsha(b)==op['before_sha256'] and b.count(op['old'])==op['count'];b=b.replace(op['old'],op['new']);assert tsha(b)==op['after_sha256']
        assert b==r['body_raw'] and tsha(b)==r['body_raw_sha256']
        assert r['full_unified_diff']==''.join(difflib.unified_diff(s['body_raw'].splitlines(True),b.splitlines(True),fromfile='teacher-original',tofile='root-local-editor'))
        edited.append(r)
    assert qrow['body_raw']==original[597]['body_raw'] and qrow['raw']==original[597]['raw'] and qrow['job']==original[597]['job']
    assert qrow['source_question_before_edit']==original[597]['question'] and tsha(qrow['source_question_before_edit'])==qrow['source_question_before_edit_sha256']
    assert qrow['full_proposed_question_record']['final_question']==qrow['question']
    result=[]
    for r in edited+[qrow]:
        seq=r['sequence'];s=original[seq];b=r['body_raw'];q=r['question'];m=s['job']['metadata']
        for kind,key in [('raw','job_id'),('jobs','id')]:
            p=Path(s['source_'+kind+'_file'])
            if str(p) not in file_hashes:assert sha(p)==s['source_'+kind+'_file_sha256'];file_hashes[str(p)]=(sha(p),{v[key]:v for v in rows(p)})
            assert file_hashes[str(p)][1][s['job']['id']]==s['raw' if kind=='raw' else 'job']
        assert dig(s['job'])==s['raw']['job_sha256'] and s['raw']['raw_text']==s['body_raw']
        assert s['raw']['finish_reason']=='eos' and s['raw']['observed_stop_token_id'] in s['raw']['effective_eos_token_ids'] and s['raw']['completion_tokens']<s['job']['max_new_tokens']
        assert tsha(b)==r['body_raw_sha256'] and tsha(q)==r['question_sha256']
        assert ''.join(b.splitlines())==r['derived_single_paragraph_body'] and tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
        assert r['proposed_messages']==[dict(role='user',content=q),dict(role='assistant',content=r['derived_single_paragraph_body'])]
        assert not any(t in q or t in b for t in TASK_LABELS) and not any(n in q or n in b for n in held)
        evidence=[]
        for text in NOTES[seq][1]:a=b.index(text);evidence.append(dict(quote=text,start=a,end=a+len(text)))
        result.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],source_grade=m['grade'],source_genre=m['genre'],source_scope=m['artifact_scope'],title=m['title'],decision='accept',body_review=dict(decision='accept',checks={k:True for k in CRITERIA},reason=NOTES[seq][0],evidence=evidence,source_card_coverage_note=NOTES[seq][2],source_card_all_slots_pass=None),query_body_review=dict(decision='accepted',checks={k:True for k in PAIR_CRITERIA},question=q,question_sha256=tsha(q),body_raw_sha256=tsha(b),derived_single_paragraph_sha256=r['derived_single_paragraph_sha256']),full_root_candidate=r,full_source_input=s,source_original_review=prior[seq],source_original_review_file=str(PRIOR),source_original_review_sha256=PSHA,source_original_review_row_sha256=dig(prior[seq]),source_candidate_file=str(QUERY if seq==597 else INPUT),source_candidate_sha256=QSHA if seq==597 else EXPECTED,source_candidate_row_sha256=dig(r),source_input_sha256=OSHA,full_original_current_job_card_question_operations_read=True,all_operations_replayed=True if seq!=597 else None,body_unchanged_query_only=seq==597,reviewer='comprehensive_trainer; independent of root editor/query author and Qwen; not expert/student-model evaluation',this_reviewer_created_edits=False,teacher_EOS_not_student_stop_or_quality_approval=True,final_Go_encoder_gate=None,global_dedupe_gate=None,new_parent_count=0,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    OUT.mkdir(exist_ok=False)
    for name,subset in [('reviews.actual24.joint.jsonl',[r for r in result if r['sequence']!=597]),('review597.query-only.jsonl',[r for r in result if r['sequence']==597])]:
        with (OUT/name).open('x',encoding='utf8') as f:
            for r in subset:f.write(canon(r)+'\n')
    write(OUT/'summary.actual25.json',dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),edited_body_pairs_actually_fulltext_read=24,edited_body_and_pair_accept=24,query_only_597_pair_accept=1,minor=0,reject=0,actual_reflection_sequences=[593,595,596,597,598,599,600],actual_parent_source_query_raw_derived_messages_SHA_and_evidence_exact=True,all24_operations_and_full_unified_diff_replayed=True,all25_actual_six_labels_and_held640_zero=True,source_files={k:v[0] for k,v in file_hashes.items()},source_original50_review_sha256=PSHA,new_parent_count=0,reviewed_versions_not_new_works=True,training_ready=False,deployment=False,final_Go_encoder_split_global_dedupe_exposure_budget_and_student_stop_not_passed=True,no_GPU_no_model_load_no_training=True))
    write(OUT/'fact-reference568.json',dict(primary_url='https://hort.extension.wisc.edu/articles/spider-plant-chlorophytum-comosum/',publisher='University of Wisconsin–Madison Division of Extension',actual_lines_read=[55,60,77,78],supports='吊兰长茎生小苗，可分离育成；不支持带回家必活，修改后已不作该保证。',not_a_new_global_horticulture_gate=True))
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.iterdir()) if p.is_file()})
    print(canon(dict(review24=sha(OUT/'reviews.actual24.joint.jsonl'),review597=sha(OUT/'review597.query-only.jsonl'),summary=sha(OUT/'summary.actual25.json'),index=sha(OUT/'artifact-index.json'))))
if __name__=='__main__':main()
