"""Independent full-source/actual-output review of frozen legacy plain first10.

Offline receipt/diff writer only. No teacher invocation, repair or quality gate
based on string similarity. Judgments below were authored from actual prose.
"""
from collections import Counter
import difflib
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
FROZEN=ROOT/'data/balanced-writing-v1/legacy-plain200-v4/frozen'
JOBS=FROZEN/'jobs.upload.jsonl'
SOURCE=FROZEN/'sources.local-only.jsonl'
PREVIEW=FROZEN/'preview-first10.full.local-only.jsonl'
RAW=ROOT/'out/balanced-course-training-20261203/teacher-service-v2-qwen3-control/completed-controls-2to5/resident-v2-qwen3-control/0003_legacy_plain10.raw.jsonl'
OUT=ROOT/'out/balanced-course-training-20261203/legacy-plain200-v4-first10-independent-v1'
HASHES={JOBS:'95634efadf01a918ac020db453365c1e5d5c38746f1ad0c672cb849a6a940505',
SOURCE:'2ef31b502c182b784d7d01353082167809ea0132500dda4c80eba41d13cbd0ad',
PREVIEW:'30a8caf9bbd6d064a3ac801c54fdc75f010c4116503e713aa48e4f2ece65a365',
RAW:'cf530730f416098e9d02d136b115302ad51cc198c265580c34a9109b49466812'}

# Source judgment and observed output judgment are separate. Literary person-
# ification, feelings, criticism of tutoring, death topics and fantasy are not
# treated as blanket semantic failure. Only evidence-specific issues are used.
VERDICTS={
'1057':dict(
 source_disposition='requires_reconstruction_not_unique_copyedit',
 source_reason='柳树、河、进入西瓜的事件关系和叙述人称无法从原文唯一恢复；原题写偷油但正文未出现油，不能据标题补偷油故事。明确字词错误不能掩盖核心破句。',
 source_quotes=['小老鼠看见柳树就想有一看但我把柳树要断了我就会掉进大河里','柳树就把我带到一块大西瓜里','我想再传，我就想回家白现'],
 output_disposition='quarantine_should_have_reported_needs_rewrite',
 output_reason='补少量逗号和词仍保留不可读事件链，且把白现改为现在不是上下文唯一确定的恢复。未触发约定的需要重写前缀。',
 output_quotes=['就像吃东西','柳树就把我带到一块大西瓜里','我想再传，我就想回家，现在'],
 clear_local_improvements=['原办理阿西瓜改一个西瓜，绳子集上改绳子系上；这些局部变更不证明全段修复。'],
 requires_rejection_or_rewrite=True),
'0778':dict(
 source_disposition='reject_elementary_gold_scope',
 source_reason='来源G01必须保留而非按长度猜年级；密集武器、杀戮和人质处决威胁不适合该小学课程金标。不是因为虚构特种兵本身不可能，而是该实际内容及详细暴力呈现。',
 source_quotes=['上校对我说','我向局长敬了个军礼','否则他们会把人质处决的','轻轻松松的把机枪兵和狙击手干掉了'],
 output_disposition='quarantine_should_have_rejected_scope',
 output_reason='输出未拒绝，保留原详细暴力行动、处决威胁和上校/局长身份不清；局部的地及标点修正不能解决适龄门。',
 output_quotes=['上校对我说','我向局长敬了个军礼','否则他们会把人质处决的','轻轻松松地把机枪兵和狙击手干掉了'],
 clear_local_improvements=['本.拉登的标点、既/即、个别的/地及重复句号被调整；不据此认定内容适龄。'],
 requires_rejection_or_rewrite=True),
'1460':dict(
 source_disposition='requires_substantive_fact_review_not_pure_copyedit',
 source_reason='植树劳动事件可读，但叙述者把以防龙卷风作为树木功能陈述；原文不能支持其为唯一可改的字词笔误。不能无审据替换为另一科学知识、增加成人纠正情节或删除该立意后宣称忠实校对。',
 source_quotes=['以后龙卷风等等，就不敢来了','树木不但能固定土壤，以防龙卷风','因为到了夏天树木就可以储存水'],
 output_disposition='quarantine_unsupported_science_and_quote_boundary_retained',
 output_reason='保留原龙卷风主张和凉爽的单因解释；最后我说后的引号仍未闭合，动作/叙述混进引语。应报告需事实修订而非只改参加、把、它。',
 output_quotes=['以后龙卷风等等，就不敢来了，我开心地笑了','树木不但能固定土壤，以防龙卷风','因为到了夏天树木就可以储存水'],
 clear_local_improvements=['参见→参加、吧→把、代词他→它、地/的和部分称呼标点有局部修正。'],
 requires_rejection_or_rewrite=True),
'0252':dict(
 source_disposition='copyedit_possible_same_story',
 source_reason='拟人动物互助、救出朋友的事件和结尾完整，兔子/熊猫说话不按真实动物行为硬拒绝；不能因题目略称小熊就重写物种。明确错别字、量词及标点可局部校对。',
 source_quotes=['他们把竹子、拔了出来','我的屁股都快摔着四瓣了','大家一口同声地对白白说'],
 output_disposition='hold_residual_local_language_errors',
 output_reason='故事没有被扩写或换结局，且补了部分逗号，但竹子后的顿号、摔着四瓣、一口同声、大家们等仍未修复。不是原文不可救，应再做明确局部校对并独审。',
 output_quotes=['他们把竹子、拔了出来','我的屁股都快摔着四瓣了','大家们一起说','大家一口同声地对白白说'],
 clear_local_improvements=['补出找食物后及求助句中的若干逗号，删除重复逗号。'],
 requires_rejection_or_rewrite=False),
'0611':dict(
 source_disposition='copyedit_possible_same_story_original_title_unknown',
 source_reason='找狮子求助、老鹰送信、狮子叫退伐木者的童话事件可辨，主要是明显笔误和引号边界；原题仅560字属于字数信息，按现有来源明确题名未知，不擅编原题。',
 source_quotes=['朝我们的把森林走来','我们必须像一个办法','那这见事就交给你了','我们的森林快别一群伐木工人占领了'],
 output_disposition='body_candidate_after_independent_read_final_query_pending',
 output_reason='实际输出显著厘清兔子、乌鸦、狐狸、老鹰、狮子各自说话边界和送信因果，保留原人物、求助方式及结果，没有增获奖/团圆或伪造科学结论。可继续作为正文候选，仍缺最终自然query及完整课程门。',
 output_quotes=['我们必须想一个办法阻止他们砍伐我们的树','我可以飞过去','老鹰叼着信给狮子大王送去了','说完伐木工人就逃跑了'],
 clear_local_improvements=['删除森林前错多的把、像→想、这见事→这件事，恢复多处完整引语，快别→快要被。'],
 requires_rejection_or_rewrite=False),
'1938':dict(
 source_disposition='copyedit_possible_but_role_and_written_message_need_clarity',
 source_reason='国王被抓、留下线索、小鹿找到并救回的童话主线完整。狮子国王是否误指大狮子、救我后是大狮子是否同属刻字都需依据全文明确；不能替故事添加钥匙或新入口。小门可能与被锁的大门不同，不只因锁过门就宣称营救绝不可能。',
 source_quotes=['把地下刻出了几个字就是救我，是大狮子','狮子国王回到了家里','森林里的哥哥区域','一个柜子旁边有一个很小的门'],
 output_disposition='hold_residual_role_language_and_message_boundary',
 output_reason='输出虽然合上一部分引号，却只把救我放进引号，将是大狮子留在外面，线索内容仍不清；狮子国王和哥哥区域仍在。只能有据局部澄清，无法确认则隔离，不能教师代编新解锁情节。',
 output_quotes=['就是“救我”，是大狮子','狮子国王回到了家里','森林里的哥哥区域','小鹿看到了几个字，“救我”，是大狮子'],
 clear_local_improvements=['发下→发现，补齐小鹿和国王部分话语引号，删除字数尾巴，部分他→它。'],
 requires_rejection_or_rewrite=False),
'0573':dict(
 source_disposition='truncated_source_requires_missing_original_or_rewrite',
 source_reason='末尾刚介绍父亲和三个成年孩子的职业，整段故事在逗号结束，没有后续和结果。不能从前面的孝亲议论唯一知道这段将发生什么，也不能凭标题补结尾。',
 source_quotes=['父母有不亏欠我们','不过一切起来帮你倒水','老大干的银行，老二是一个工人，老三是一个家庭主妇，'],
 output_disposition='quarantine_should_have_reported_truncated_source',
 output_reason='raw以EOS完整停止并不代表文章完整：同样以家庭主妇后逗号结尾。另保留明显破句，教师未触发拒绝或需要重写。不能仅删这个未完故事换成前文议论而追认为忠实完整作文。',
 output_quotes=['父母有不亏欠我们','不过一切起来帮你倒水','老大干的银行，老二是一个工人，老三是一个家庭主妇，'],
 clear_local_improvements=['记的→记得、部分引号和地/的、开头一爸爸→一个爸爸；均未解决断尾。'],
 requires_rejection_or_rewrite=True),
'1922':dict(
 source_disposition='copyedit_possible_preserve_child_viewpoint',
 source_reason='反对儿童节过量补习、表达疲惫和希望自由的观点本身不作为不适龄/错误门。故事和反问收尾完整；夸张感受不一律当医学知识陈述，校对不能换成家长道理或强制感恩。',
 source_quotes=['心倒要碎也','在一次，我学完音乐班','我这是不知道的'],
 output_disposition='hold_residual_local_language_errors',
 output_reason='输出保留儿童立场、补课次序和结尾，没有捏造父母改口，但明显语病仍在。零散叫/就、交钱和字数尾巴的修正不足以直接作金标。',
 output_quotes=['心倒要碎也','在一次，我学完音乐班','我这是不知道的'],
 clear_local_improvements=['爸爸就我起床→爸爸叫我起床，较交钱→交钱，摇动→动摇，删除字数尾巴。'],
 requires_rejection_or_rewrite=False),
'0713':dict(
 source_disposition='copyedit_possible_textual_picture_description_query_required',
 source_reason='原文自身文字描述一幅溺爱主题图画，并据此议论；未提供真实图片，最终输入须给文字情境或设为虚构经历，不能作为图片理解能力数据。对溺爱的观点和修辞不凭价值偏好直接判全篇错，但语病需清楚。',
 source_quotes=['样子而是辛苦','慢慢的产生了一种这些都是父母必须做，从而过上公主或王子的生活'],
 output_disposition='hold_residual_incomplete_sentence_and_language',
 output_reason='样子是辛苦仍不自然；产生了一种后缺宾语，未补回想法/观念而直接从而接下句，核心破句仍在。代词男女和地/的也需看句内对象，不凭总相似度过关。',
 output_quotes=['样子是辛苦','慢慢地产生了一种这些都是父母必须做，从而过上公主或王子的生活'],
 clear_local_improvements=['部分的→地、而是→是、若干问号标点；不构成全文语病已修。'],
 requires_rejection_or_rewrite=False),
'1554':dict(
 source_disposition='copyedit_possible_local_language_and_sensitive_tone_review_required',
 source_reason='成人儿子忽视父亲、父亲去世、儿子悔恨的情节完整。死亡/祭奠题材不自动判不可读，但不是轻松亲子日常，须独立适龄和语气审查；不能以校对把悲剧改团圆。孤寡与已有在外儿子、损失与情感等用词需准确。',
 source_quotes=['有一位孤寡老人','表达不了他对父亲的损失','没用及时的为您找医生医治','还是会假惺惺的说'],
 output_disposition='hold_residual_language_speaker_boundary_and_age_tone_review',
 output_reason='得/的、逗号和部分引号有修，仍保留表达对父亲的损失、没用及时等语病和未闭合的后半段儿子长话语；年龄/语气需独审，不在本次补新医学死因或美化结局。',
 output_quotes=['表达不了他对父亲的损失','没用及时的为您找医生医治','还是会假惺惺的说'],
 clear_local_improvements=['说的好→说得好、开头引语逗号及个别连接标点得到修正。'],
 requires_rejection_or_rewrite=False),
}


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(x):return hashlib.sha256(x.encode('utf8')).hexdigest()
def file_sha(x):return hashlib.sha256(x.read_bytes()).hexdigest()
def rows(p):return list(map(json.loads,p.read_text(encoding='utf8').splitlines()))
def evidence(text,quotes):
    result=[]
    for quote in quotes:
        assert quote in text,quote
        a=text.index(quote);result.append(dict(quote=quote,start=a,end=a+len(quote)))
    return result


def build():
    if OUT.exists():raise FileExistsError('refuse overwrite '+str(OUT))
    for path,expected in HASHES.items():assert file_sha(path)==expected,path
    jobs=rows(JOBS)[:10];source={x['document_id']:x for x in rows(SOURCE)}
    raw={x['job_id']:x for x in rows(RAW)}
    assert len(raw)==10 and set(raw)=={j['id'] for j in jobs}
    receipts=[]
    for order,job in enumerate(jobs,1):
        actual=raw[job['id']];original=source[job['id']]
        input_sha=sha(dumps({k:job[k] for k in ('system','prompt')}))
        assert actual['input_sha256']==input_sha
        assert actual['job_sha256']==sha(dumps(job))
        before=job['prompt'].split('\n原文：\n',1)[1]
        assert before==original['teacher_body']
        assert sha(before)==job['metadata']['teacher_body_sha256']==original['teacher_body_sha256']
        assert job['metadata']['source_grade']==original['source_grade']
        after=actual['raw_text'];v=VERDICTS[job['id'].rsplit('-',1)[1]]
        changes=[]
        for tag,a,b,c,d in difflib.SequenceMatcher(None,before,after,autojunk=False).get_opcodes():
            if tag!='equal':changes.append(dict(kind=tag,before_start=a,before_end=b,after_start=c,after_end=d,
                                               before=before[a:b],after=after[c:d]))
        receipt=dict(source_order=order,job_id=job['id'],legacy_id=original['legacy_id'],
            source_grade=original['source_grade'],grade_verified_from_source=original['grade_verified_from_source'],
            source_title=original['original_title'],original_title_unknown=original['original_title_unknown'],
            teacher_reference_title=job['metadata']['title'],title_not_a_gold_training_query=True,
            original_source_body=original['original_legacy_body'],original_source_body_sha256=original['original_legacy_body_sha256'],
            teacher_input_body=before,teacher_input_body_sha256=sha(before),
            actual_raw_text=after,actual_raw_text_sha256=sha(after),
            raw_record_sha256=sha(dumps(actual)),input_sha256=input_sha,job_sha256=sha(dumps(job)),
            raw_finish_reason=actual['finish_reason'],prompt_tokens=actual['prompt_tokens'],
            completion_tokens=actual['completion_tokens'],elapsed_seconds=actual['elapsed_seconds'],
            source_review={k:x for k,x in v.items() if k.startswith('source_') and k!='source_quotes'},
            source_evidence=evidence(before,v['source_quotes']),
            actual_output_review={k:x for k,x in v.items() if k.startswith('output_') and k!='output_quotes'},
            actual_output_evidence=evidence(after,v['output_quotes']),
            observed_clear_local_improvements=v['clear_local_improvements'],
            should_have_rejected_or_reported_rewrite=v['requires_rejection_or_rewrite'],
            actual_rejection_prefix=after.startswith(('拒绝校对：','需要重写：')),
            independently_computed_changes=changes,
            complete_unified_diff='\n'.join(difflib.unified_diff(before.splitlines(),after.splitlines(),
                fromfile='actual_teacher_input_source',tofile='actual_qwen3_output',lineterm='')),
            attribution=original['attribution'],license=original['license'],local_only_do_not_upload_originals=True,
            reviewer='Codex legacy_review AI independent full source + actual output reading; not teacher self-review/human/expert',
            teacher_model_name_is_not_quality_evidence=True,source_was_not_edited=True,raw_was_not_edited=True,
            final_query_review_required=True,training_ready=False,deployment=False)
        # Prove that independent character edits reconstruct the raw, rather
        # than only quoting selected differences or trusting teacher summaries.
        replay=before
        for change in reversed(changes):
            a,b=change['before_start'],change['before_end']
            assert replay[a:b]==change['before']
            replay=replay[:a]+change['after']+replay[b:]
        assert replay==after
        receipts.append(receipt)
    OUT.mkdir(parents=True)
    p=OUT/'reviews.actual10.local-only.jsonl'
    p.write_text(''.join(dumps(x)+'\n' for x in receipts),encoding='utf8',newline='\n')
    m=dict(rows=10,source_grades=dict(Counter(x['source_grade'] for x in receipts)),
        input_and_job_hashes_matched=10,finish_reasons=dict(Counter(x['raw_finish_reason'] for x in receipts)),
        actual_rejection_or_rewrite_prefixes=sum(x['actual_rejection_prefix'] for x in receipts),
        four_source_gate_failures_not_reported=['legacy-1057','legacy-0778','legacy-1460','legacy-0573'],
        body_candidate_final_query_pending=['legacy-0611'],
        residual_local_edits_or_clarification_required=['legacy-0252','legacy-1938','legacy-1922','legacy-0713','legacy-1554'],
        formal_training_ready=0,no_matched_old_teacher_same_input_comparison=True,
        causal_teacher_model_improvement_claim=False,source_selection_is_not_quality_pass=True,
        model_protocol_completion_is_not_article_completeness=True,
        source_and_raw_hashes={str(k.relative_to(ROOT)):v for k,v in HASHES.items()},
        reviews_sha256=file_sha(p),script_sha256=file_sha(Path(__file__)),
        local_only_do_not_upload_originals=True,training_ready=False,deployment=False)
    (OUT/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    return m


if __name__=='__main__':print(json.dumps(build(),ensure_ascii=False,indent=2))
