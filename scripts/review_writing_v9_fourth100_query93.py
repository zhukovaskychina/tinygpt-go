"""Traceable manual question/full-body pairing review, not automatic semantic approval."""
from pathlib import Path
from datetime import datetime
from collections import Counter
import sys
from review_writing_v9_root26 import rows,sha,tsha,dig,canon,write
from prompt_contract import TASK_LABELS
BASE=Path('data/balanced-writing-v1/body-batch-v9')
SOURCE=BASE/'fourth100-natural-query93-candidate-v1/pairs.actual93.candidate.jsonl'
REGISTRY=BASE/'fourth100-body-content-reviewed93-v1/parents.actual93.content-reviewed.jsonl'
OUT=BASE/'fourth100-natural-query93-independent-v1'
EXPECTED='d34161208eda8016549aec59993994cb9e4eec0a69061d8cff948fe678919194'
REGSHA='eece66ac15c7b033d005b76e5591144a9a79be7cef0546e6d6d16b6d5de99084'
CHECKS=['natural_unlabelled_query','question_premises_supported','title_topic_and_genre_match','reader_grade_and_length_target_match','document_fields_and_intent_match','assistant_body_only_no_added_explanation']

def prepare():
    assert sha(SOURCE)==EXPECTED and sha(REGISTRY)==REGSHA
    data=rows(SOURCE);registry={r['parent_document_id']:r for r in rows(REGISTRY)}
    assert len(data)==93 and len({r['parent_document_id'] for r in data})==93
    for r in data:
        parent=registry[r['parent_document_id']]
        assert all(r[k]==v for k,v in parent.items())
        assert r['source_registry_sha256']==REGSHA
        assert tsha(r['body_raw'])==r['body_raw_sha256'] and tsha(r['question'])==r['question_sha256']
        assert ''.join(r['body_raw'].splitlines())==r['derived_single_paragraph_body']
        assert tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
        assert r['messages']==[dict(role='user',content=r['question']),dict(role='assistant',content=r['derived_single_paragraph_body'])]
        assert not any(t in m['content'] for m in r['messages'] for t in TASK_LABELS)
        assert r['training_ready'] is False and r['deployment'] is False and r['query_review_pass'] is False
    OUT.mkdir(exist_ok=False)
    write(OUT/'input-binding.json',dict(started_at=datetime.now().astimezone().isoformat(timespec='seconds'),source=str(SOURCE),source_sha256=EXPECTED,source_registry=str(REGISTRY),source_registry_sha256=REGSHA,pairs=93,all_raw_question_body_messages_and_whitespace_derivation_SHA_exact=True,mechanical_check_is_not_semantic_approval=True,training_ready=False,deployment=False))

def save(batch,notes):
    assert sha(SOURCE)==EXPECTED and sha(REGISTRY)==REGSHA
    data={r['sequence']:r for r in rows(SOURCE)};out=[]
    for seq,decision,observation,quotes,issues in notes:
        assert decision in ['accepted','minor','reject'];r=data[seq];evidence=[]
        for scope,q in quotes:
            text=r['question'] if scope=='question' else r['body_raw'];a=text.index(q)
            evidence.append(dict(scope=scope,quote=q,start=a,end=a+len(q)))
        checks={k:True for k in CHECKS};checks.update({k:False for k in issues})
        if decision=='accepted':assert all(checks.values())
        out.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],query_id=r['query_id'],source_grade=r['grade'],source_genre=r['genre'],source_scope=r['artifact_scope'],title=r['title'],decision=decision,observation=observation,checks=checks,issues=issues,evidence=evidence,full_actual_pair=r,actual_question_and_entire_body_read=True,source_candidate_file_sha256=EXPECTED,source_registry_sha256=REGSHA,source_pair_row_sha256=dig(r),question_sha256=r['question_sha256'],raw_body_sha256=r['body_raw_sha256'],derived_body_sha256=r['derived_single_paragraph_sha256'],reviewer='comprehensive_trainer AI; not root query author; not expert or student model evaluation',this_review_created_query_or_body_edits=False,body_prior_approval_does_not_replace_pair_review=True,new_parent_count=0,source_card_all_details_pass=None,final_Go_encoder_gate=None,global_dedupe_gate=None,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    (OUT/'receipts').mkdir(exist_ok=True)
    with (OUT/'receipts'/f'{batch}.jsonl').open('x',encoding='utf8') as f:
        for r in out:f.write(canon(r)+'\n')
    print(canon(dict(batch=batch,actual_pairs_read=len(out),decisions={d:sum(r['decision']==d for r in out) for d in ['accepted','minor','reject']})))

def finalize():
    assert sha(SOURCE)==EXPECTED and sha(REGISTRY)==REGSHA
    source={r['sequence']:r for r in rows(SOURCE)}
    manifest=__import__('json').loads((REGISTRY.parent/'manifest.json').read_text(encoding='utf8'))
    for path,h in manifest['source_sha256'].items():assert sha(Path(path))==h
    approvals=[]
    for p in source.values():
        path=Path('data/balanced-writing-v1')/p['content_approval_receipt']
        assert str(path).replace('\\','/') in {str(Path(k)).replace('\\','/') for k in manifest['source_sha256']}
        candidates=rows(path);matches=[(i,a) for i,a in enumerate(candidates,1) if a['sequence']==p['sequence']]
        assert len(matches)==1;line,a=matches[0]
        assert a['parent_document_id']==p['parent_document_id']
        if 'original_content_verdict' in a:assert a['original_content_verdict']=='accept'
        else:assert a['decision'] in ['accept','accept_edited_body_candidate','accept_original_candidate']
        if p['sequence']==335:
            assert a['body_sha256']==p['body_raw_sha256']
            selected=Path(a['source_file']);assert sha(selected)==a['source_file_sha256']
            assert any(p['body_raw']==v.get('body_raw',v.get('body_after_raw')) for v in rows(selected))
        else:
            approved=a.get('body_raw',a.get('full_root_candidate',{}).get('body_raw'))
            assert approved==p['body_raw']
        approvals.append(dict(sequence=p['sequence'],parent_document_id=p['parent_document_id'],body_sha256=p['body_raw_sha256'],approval_file=str(path),approval_sha256=sha(path),approval_line=line,approval_row_sha256=dig(a),new_body_semantic_verdict=None))
    write(OUT/'prior-body-approval-bindings.json',dict(rows=93,all_body_approval_files_lines_rows_and_bodies_exact=True,this_reviewer_edited_none_of_these93_bodies=True,body_approvals_referenced_not_reissued=True,approvals=approvals))
    reviewed=sorted([r for p in sorted((OUT/'receipts').glob('*.jsonl')) for r in rows(p)],key=lambda r:r['sequence'])
    assert len(reviewed)==93 and len({r['sequence'] for r in reviewed})==93
    assert {r['sequence'] for r in reviewed}==set(source)
    for r in reviewed:
        pair=source[r['sequence']]
        assert r['full_actual_pair']==pair and r['source_pair_row_sha256']==dig(pair)
        assert r['source_candidate_file_sha256']==EXPECTED and r['source_registry_sha256']==REGSHA
        assert r['question_sha256']==tsha(pair['question']) and r['raw_body_sha256']==tsha(pair['body_raw'])
        assert r['actual_question_and_entire_body_read'] and set(r['checks'])==set(CHECKS)
        assert r['training_ready'] is False and r['deployment'] is False
        for e in r['evidence']:
            text=pair['question'] if e['scope']=='question' else pair['body_raw']
            assert text[e['start']:e['end']]==e['quote']
        assert not any(t in m['content'] for m in pair['messages'] for t in TASK_LABELS)
        if r['decision']=='accepted':assert all(v is True for v in r['checks'].values())
    target=OUT/'reviews.actual93.jsonl'
    with target.open('x',encoding='utf8') as f:
        for r in reviewed:f.write(canon(r)+'\n')
    summary=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),source=str(SOURCE),source_sha256=EXPECTED,registry_sha256=REGSHA,actual_full_question_and_body_pairs_read=93,decisions=dict(Counter(r['decision'] for r in reviewed)),minor_sequences=[r['sequence'] for r in reviewed if r['decision']=='minor'],raw_body_characters=sum(len(r['body_raw']) for r in source.values()),question_characters=sum(len(r['question']) for r in source.values()),grade_counts=dict(Counter(r['grade'] for r in source.values())),genre_counts=dict(Counter(r['genre'] for r in source.values())),application_document_rows=[r['sequence'] for r in source.values() if r['genre']=='应用文'],all_93_parent_body_question_derived_message_SHA_exact=True,all_93_actual_six_labels_absent=True,all_93_verbatim_evidence_offsets_and_pair_identities_verified=True,all_93_actual_question_and_entire_body_read=True,AI_agent_review_not_expert_or_student_model_eval=True,prior_body_approval_not_substitute_for_pair_review=True,body_content_recertification=False,this_review_created_query_or_body_edits=False,new_parent_count=0,query_revisions_require_new_independent_review=True,full_source_card_slot_certification=False,final_Go_encoder_global_dedupe_split_and_budget_gates_not_passed=True,training_ready=False,deployment=False)
    summary.update(prior93_body_approval_file_line_row_and_body_SHA_exact=True,all93_new_body_semantic_verdict=None,optional_body_wording_review_note=dict(sequence=381,note='清晨写当天晚报的称谓可另请root核，发行时间和地域不明，不在本配对审强判物理/专业事实错误，不自动推翻先前正文收据。'))
    write(OUT/'summary.actual93.json',summary)
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()})
    print(canon({'reviews':sha(target),'summary':sha(OUT/'summary.actual93.json'),'index':sha(OUT/'artifact-index.json'),'decisions':summary['decisions'],'minor_sequences':summary['minor_sequences']}))

if __name__=='__main__':
    finalize() if '--finalize' in sys.argv else prepare()
