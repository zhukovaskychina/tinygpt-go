"""Finite manual joint review; identity checks never substitute for content reading."""
from pathlib import Path
from datetime import datetime
from collections import Counter
import difflib,json
from review_writing_v10_401450 import rows,sha,tsha,dig,canon,write,CRITERIA,CODES
from prompt_contract import TASK_LABELS
BASE=Path('data/balanced-writing-v1/body-batch-v10')
SOURCE=BASE/'natural-query97-candidate-v1/pairs.actual97.candidate.jsonl'
EDITS=BASE/'451-500-root-editor-v1/edits.actual17.candidate.jsonl'
OUT=BASE/'natural-query97-joint-independent-v1'
EXPECTED='691c8317f0e304e4489fd8062755fce2dc414dc8b350c6fdd3fe4dfc113d19ba'
EDIT_SHA='c637c1a3b62f7b020893414030b56e178d7c0d6ada8a6403a4680078860a23c7'
PRIOR={
'401-450-comprehensive-independent-v1/reviews.actual50.jsonl':('c0d89516d7affd26ba40c4cf960d1d1ca3a0ca0c4314619f711a37f4f52266d2','accept',37),
'401-450-edits13-root-independent-v1/reviews.actual13.jsonl':('5375015f3c0dc725595bd7d3789b171dae47862bb026742b44a3f17d3e7520b9','accept_edited_body_candidate',13),
'451-500-root-independent-v1/reviews.actual50.jsonl':('f57e8e4d5b423d5253c2f9c66709c7c8311d63ac00a9ea36f2785d32d4af6b8e','accept_original_body_candidate',30)}
PAIR_CHECKS=['natural_unlabelled_query','question_premises_supported','title_topic_and_genre_match','reader_grade_and_length_target_match','document_fields_and_intent_match','assistant_body_only']

def prepare():
    assert sha(SOURCE)==EXPECTED and sha(EDITS)==EDIT_SHA
    data=rows(SOURCE);edits={r['sequence']:r for r in rows(EDITS)}
    assert len(data)==97 and len({r['parent_document_id'] for r in data})==97 and len(edits)==17
    assert not {r['parent_document_id'] for r in data}&{'body-v10-plain-0468','body-v10-plain-0487','body-v10-plain-0489'}
    original={}
    inputs={}
    for name in ['first50','last50']:
        p=BASE/f'401-500-full-review-input-v1/{name}.full-review.input.jsonl';inputs[str(p)]=sha(p)
        for r in rows(p):original[r['sequence']]=r
    counts=Counter();approvals={}
    for name,(h,decision,n) in PRIOR.items():
        assert sha(BASE/name)==h
        approvals[name]={r['sequence']:(line,r) for line,r in enumerate(rows(BASE/name),1) if r['decision']==decision}
        assert len(approvals[name])==n
    for r in data:
        seq=r['sequence'];o=original[seq];m=o['job']['metadata']
        assert r['source_job']==o['job'] and r['source_job_sha256']==dig(o['job'])==o['raw']['job_sha256']
        assert r['parent_document_id']==m['original_work_id'] and r['source_card_brief']==m['content_brief']
        assert r['body_raw_sha256']==tsha(r['body_raw']) and r['question_sha256']==tsha(r['question'])
        assert r['derived_single_paragraph_body']==''.join(r['body_raw'].splitlines())
        assert tsha(r['derived_single_paragraph_body'])==r['derived_single_paragraph_sha256']
        assert r['messages']==[dict(role='user',content=r['question']),dict(role='assistant',content=r['derived_single_paragraph_body'])]
        assert not any(t in m['content'] for m in r['messages'] for t in TASK_LABELS)
        assert r['training_ready'] is False and r['deployment'] is False and r['new_parent_count']==0
        for f in ['source_raw_file','source_jobs_file']:assert sha(Path(o[f]))==o[f+'_sha256']
        if seq in edits:
            e=edits[seq];assert r['body_raw']==e['body_raw'] and e['source_body_raw']==o['body_raw']
            assert e['source_card']==r['source_card_brief'] and e['source_job']==r['source_job']
            b=e['source_body_raw'];assert tsha(b)==e['source_body_sha256']
            for op in e['operations']:
                assert tsha(b)==op['before_sha256'] and b.count(op['old'])==op['count']
                b=b.replace(op['old'],op['new']);assert tsha(b)==op['after_sha256']
            assert b==e['body_raw'] and e['body_raw_sha256']==tsha(b)
            assert e['full_unified_diff']==''.join(difflib.unified_diff(e['source_body_raw'].splitlines(True),b.splitlines(True),fromfile='original',tofile='root-editor-v1'))
            assert r['prior_body_independent_approval'] is False
        else:
            name=r['prior_body_receipt'];line,a=approvals[name][seq]
            approved=a.get('body_raw',a.get('full_original_input',{}).get('body_raw'))
            assert approved==r['body_raw'] and a['body_raw_sha256']==r['body_raw_sha256']
            assert r['prior_body_independent_approval'] is True
            counts[name]+=1
    assert counts==Counter({k:v[2] for k,v in PRIOR.items()})
    heldpath=Path('data/balanced-writing-v1/plan/forbidden_entities.json');held=json.loads(heldpath.read_text(encoding='utf8'))
    assert len(set(held))==640
    hits=[r['sequence'] for r in data if any(n in r['question'] or n in r['body_raw'] for n in held)]
    assert not hits
    OUT.mkdir(exist_ok=False)
    write(OUT/'input-binding.json',dict(started_at=datetime.now().astimezone().isoformat(timespec='seconds'),source=str(SOURCE),source_sha256=EXPECTED,edited17_source=str(EDITS),edited17_source_sha256=EDIT_SHA,prior_approval_sources=PRIOR,original_input_hashes=inputs,pairs=97,pending_independent_body_reviews=17,already_approved_bodies=80,held640_source_sha256=sha(heldpath),held640_hits=hits,all_query_body_derived_messages_raw_job_and_ops_SHA_exact=True,three_quarantined_parents_excluded=True,mechanical_validation_not_semantic_approval=True,training_ready=False,deployment=False))

def save(batch,notes):
    assert sha(SOURCE)==EXPECTED and sha(EDITS)==EDIT_SHA
    data={r['sequence']:r for r in rows(SOURCE)};edits={r['sequence']:r for r in rows(EDITS)};out=[]
    for seq,decision,observation,quotes,pair_issues,body_review in notes:
        r=data[seq];evidence=[]
        for scope,q in quotes:
            t=r['question'] if scope=='question' else r['body_raw'];a=t.index(q)
            evidence.append(dict(scope=scope,quote=q,start=a,end=a+len(q)))
        pc={k:True for k in PAIR_CHECKS};pc.update({k:False for k in pair_issues})
        assert decision in ['accepted','minor','reject']
        if seq in edits:
            assert body_review is not None
            bd,bo,bq,bi,card_note=body_review;bc={k:True for k in CRITERIA}
            for k,v in bi.items():bc[CODES[k]]=None if v.startswith('UNVERIFIED:') else False
            body_ev=[]
            for q in bq:
                a=r['body_raw'].index(q);body_ev.append(dict(quote=q,start=a,end=a+len(q)))
            if bd=='accept':assert all(v is True for v in bc.values())
            body=dict(decision=bd,observation=bo,checks=bc,issues={CODES[k]:v for k,v in bi.items()},evidence=body_ev,source_card_coverage_note=card_note,full_original_and_new_card_ops_read=True,full_root_candidate=edits[seq],source_candidate_row_sha256=dig(edits[seq]),source_file_sha256=EDIT_SHA,reviewer_is_not_editor=True)
        else:
            assert body_review is None
            name=r['prior_body_receipt'];expected,accepted,n=PRIOR[name];line,a=next((line,a) for line,a in enumerate(rows(BASE/name),1) if a['sequence']==seq)
            assert a['decision']==accepted and sha(BASE/name)==expected
            body=dict(decision='prior_independent_approval_only',new_body_semantic_verdict=None,prior_approval_file=str(BASE/name),prior_approval_file_sha256=expected,prior_approval_line=line,prior_approval_row_sha256=dig(a),body_reviewer_is_this_body_editor=seq in [402,404,405,409,415,425,428,429,434,441,442,444,449],not_reapproving_own_edits=True)
        if decision=='accepted':assert all(pc.values()) and body['decision'] in ['accept','prior_independent_approval_only']
        out.append(dict(sequence=seq,parent_document_id=r['parent_document_id'],query_id=r['query_id'],source_grade=r['grade'],source_genre=r['genre'],source_scope=r['artifact_scope'],writing_subtype=r['writing_subtype'],decision=decision,pairing_observation=observation,pairing_checks=pc,pairing_issues=pair_issues,evidence=evidence,body_review=body,full_actual_pair=r,question_and_entire_actual_body_read=True,source_file_sha256=EXPECTED,source_pair_row_sha256=dig(r),question_sha256=r['question_sha256'],raw_body_sha256=r['body_raw_sha256'],derived_body_sha256=r['derived_single_paragraph_sha256'],reviewer='comprehensive_trainer AI; independent of root query/17-edit authors; not expert/student model eval',created_query_or_body_edits=False,new_parent_count=0,final_Go_encoder_gate=None,global_dedupe_gate=None,training_ready=False,deployment=False,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    (OUT/'receipts').mkdir(exist_ok=True)
    with (OUT/'receipts'/f'{batch}.jsonl').open('x',encoding='utf8') as f:
        for r in out:f.write(canon(r)+'\n')
    print(canon(dict(batch=batch,actual_pairs_read=len(out),decisions=dict(Counter(r['decision'] for r in out)))))

if __name__=='__main__':prepare()
