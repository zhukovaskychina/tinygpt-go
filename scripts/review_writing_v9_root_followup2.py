"""Freeze the independent full-text read of root's 392/398 v2, without editing it."""
from pathlib import Path
from datetime import datetime
import difflib
from review_writing_v9_root26 import SOURCE,INPUT,rows,sha,tsha,dig,canon,write,CRITERIA
from finalize_writing_v9_root26_review import validate_review,replay

FOLLOW=Path('data/balanced-writing-v1/body-batch-v9/351-400-root-followup2-v2/edits.actual2.candidate.jsonl')
DEST=Path('data/balanced-writing-v1/body-batch-v9/351-400-root-followup2-independent-v1')
EXPECTED='5fe67c3e070cdd349584a7cd27ad69ece346f50c8df46433143bb7944e6f86af'
JUDGMENTS={
392:('全文复审新版后，妈妈的退水声与随后“随着退水慢慢向海面退去”现在方向一致；下一波又上岸属于后续浪次。继续明确站在护栏后观察沙色，未触摸浪边。保留浪线、银蛇和呼吸的文学写景，不升级为潮汐知识认证。',['那是水退去的脚步声。','随着退水慢慢向海面退去','我仍站在护栏后'],'家人、安全观景、泡沫散点、湿沙深浅与下一波变化覆盖；不补潮时、物种或精确测量。不将未界定的远处视线位置扩大成另一确定错误。'),
398:('全文复审新版后，老大爷/大爷/阿姨统一为关系称呼，没有额外张李姓名。两人均有明确同意，阿姨点头发生在点色前；天黑前洗回与随后颜色淡去衔接。药水、影子颜色、颜料桶装笑声均在童话约定中，不作现实染色知识。',['他抬头对路过的老大爷说','点头答应后，影子边缘才浮起几个半透明的粉色圆圈','天黑前，我就把这些颜色洗掉'],'点色征询、居民自主选择及天黑前恢复覆盖。讲过笑话的先行交谈未逐句展示，不据此臆定未征同意听笑话。')}

def main():
    assert sha(FOLLOW)==EXPECTED
    previous={r['sequence']:r for r in rows(SOURCE)};inputs={r['sequence']:r for r in rows(INPUT)};data=rows(FOLLOW)
    assert len(data)==2 and {r['sequence'] for r in data}==set(JUDGMENTS)
    DEST.mkdir(exist_ok=False);reviews=[]
    for c in data:
        seq=c['sequence'];p=previous[seq];i=inputs[seq]
        assert c['source_body_raw']==p['source_body_raw']==i['body_raw']
        assert c['source_card']==p['source_card']==i['job']['metadata']['content_brief']
        assert c['source_input_sha256']==sha(INPUT) and c['prior_candidate_file_sha256']==sha(SOURCE)
        assert c['prior_candidate_body_sha256']==p['body_raw_sha256']
        assert c['prior_operations']==p['operations']==c['operations']
        assert replay(c['source_body_raw'],c['prior_operations'])==p['body_raw']
        assert replay(p['body_raw'],c['operations_from_prior'])==c['body_raw']
        assert c['full_unified_diff']==''.join(difflib.unified_diff(c['source_body_raw'].splitlines(True),c['body_raw'].splitlines(True),fromfile='original',tofile='current-v2'))
        assert dig(i['job'])==i['raw']['job_sha256']
        for f in ['source_raw_file','source_jobs_file']:assert sha(Path(i[f]))==i[f+'_sha256']
        b=c['body_raw'];s=c['source_body_raw'];observation,quotes,card=JUDGMENTS[seq]
        evidence=[dict(quote=q,start=b.index(q),end=b.index(q)+len(q)) for q in quotes]
        diff=[dict(tag=t,before_start=a,before_end=z,after_start=j,after_end=k,before=s[a:z],after=b[j:k]) for t,a,z,j,k in difflib.SequenceMatcher(None,s,b,autojunk=False).get_opcodes() if t!='equal']
        r=dict(sequence=seq,parent_document_id=c['parent_document_id'],source_grade=c['grade'],source_genre=c['genre'],source_scope=c['artifact_scope'],title=c['title'],decision='accept',observation=observation,checks={k:True for k in CRITERIA},issues={},evidence=evidence,source_card_coverage_note=card,full_source_job=i['job'],full_root_candidate=c,root_candidate_row_sha256=dig(c),source_file_sha256=EXPECTED,prior_source_file_sha256=sha(SOURCE),complete_original_to_current_character_diff=diff,original_and_new_fulltext_read=True,actual_card_and_operations_read=True,not_author_or_editor_of_this_revision=True,this_review_created_edits=False,legacy_operations_field_is_prior_only=True,full_current_chain_is_prior_operations_plus_operations_from_prior=True,new_parent_count=0,body_accept_not_student_or_expert_certification=True,query_gate=None,student_final_encoder_gate=None,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds'))
        validate_review(r);reviews.append(r)
    target=DEST/'reviews.actual2.jsonl'
    with target.open('x',encoding='utf8') as f:
        for r in reviews:f.write(canon(r)+'\n')
    write(DEST/'summary.actual2.json',dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),source=str(FOLLOW),source_sha256=EXPECTED,prior_source_sha256=sha(SOURCE),actual_original_prior_current_fulltext_pairs_read=2,decisions={'accept':2},sequences=[392,398],all_source_original_prior_current_SHA_and_operations_and_full_unified_diff_exact=True,all11_rubrics_evidence_offsets_and_six_labels_verified=True,old26_review_preserved_24_accept_2_minor=True,latest_two_replace_same_two_parents_not28_or_new_works=True,legacy_operations_field_not_claimed_to_generate_current_by_itself=True,new_parent_count=0,this_review_created_body_edits=False,no_GPU_or_model_load=True,not_expert_or_student_model_eval=True,query_and_final_encoder_and_global_dedupe_budget_not_passed=True,training_ready=False,deployment=False))
    write(DEST/'artifact-index.json',{str(p):sha(p) for p in sorted(DEST.rglob('*')) if p.is_file()})
    print(canon({p.name:sha(p) for p in DEST.iterdir() if p.is_file()}))

if __name__=='__main__':main()
