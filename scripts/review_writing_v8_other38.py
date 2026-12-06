"""Archive another editor's 38 full-text candidates, with two explicit replacements."""
from pathlib import Path
from datetime import datetime
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write,CRITERIA,CODES

BASE=Path('data/balanced-writing-v1/body-batch-v8/omp1-first76-legacy-independent-v1')
SOURCE=BASE/'local-edits.actual38.candidate.jsonl'
FOLLOWUP=BASE/'local-edit-followup.actual2.v2.candidate.jsonl'
OUT=Path('data/balanced-writing-v1/body-batch-v8/omp1-first76-edits-independent-v1')

def candidates():
    assert sha(SOURCE)=='38949d6cdab5bdd9c9420d9876eff91fed146a95f52bad2e0d10c6e193db5cb8'
    assert sha(FOLLOWUP)=='6be9bc1e752eb375cd50e1af880e6ff30b2711b02e944fe07b161970ba7325a8'
    original=rows(SOURCE);updates=rows(FOLLOWUP)
    assert len(original)==38 and len(updates)==2
    mapping={r['original_work_id']:r for r in original}
    assert len(mapping)==38
    for r in updates:
        assert r['original_work_id'] in mapping
        assert r['body_before_raw']==mapping[r['original_work_id']]['body_before_raw']
        mapping[r['original_work_id']]=r
    return sorted(mapping.values(),key=lambda r:r['original_review']['sequence'])

def prepare():
    data=candidates();inputs=rows(Path(data[0]['original_review']['input_file']))
    imap={r['sequence']:r for r in inputs}
    for r in data:
        o=r['original_review'];i=imap[o['sequence']]
        assert sha(Path(o['input_file']))==r['source_input_file_sha256']
        assert dig(i)==r['source_input_row_sha256']
        assert i['job']==o['source_job'] and dig(i['job'])==r['source_job_sha256']
        assert i['body_raw']==r['body_before_raw'] and tsha(r['body_before_raw'])==r['body_before_raw_sha256']
        assert tsha(r['body_after_raw'])==r['body_after_raw_sha256']
        assert sha(Path(o['source_raw_file']))==r['source_raw_file_sha256']
        assert sha(Path(o['source_jobs_file']))==o['source_jobs_file_sha256']
        b=r['body_before_raw']
        for op in r['editing_operations']:
            a,z=op['start_in_previous_text'],op['end_in_previous_text']
            assert b[a:z]==op['before']
            b=b[:a]+op['after']+b[z:]
        assert b==r['body_after_raw']
        b=r['body_before_raw']
        for d in reversed(r['complete_character_diff']):
            assert b[d['before_start']:d['before_end']]==d['before']
            b=b[:d['before_start']]+d['after']+b[d['before_end']:]
        assert b==r['body_after_raw']
        assert r['body']==''.join(x.strip() for x in b.splitlines() if x.strip()) and tsha(r['body'])==r['body_sha256']
    OUT.mkdir(exist_ok=False)
    write(OUT/'input-binding.json',dict(started_at=datetime.now().astimezone().isoformat(timespec='seconds'),base_file_sha256=sha(SOURCE),followup_sha256=sha(FOLLOWUP),rows=38,replaced_sequences=[33,72],source_input_sha256=sha(Path(data[0]['original_review']['input_file'])),all38_source_hash_job_body_bindings_and_operations_diff_exact=True,prior_author_decisions_not_used_as_content_verdict=True,no_model_load=True,training_ready=False,deployment=False))

def save(batch,notes):
    mapping={r['original_review']['sequence']:r for r in candidates()};output=[]
    for seq,decision,observation,quotes,issues,card_note in notes:
        assert decision in ['accept','minor','quarantine'];r=mapping[seq];b=r['body_after_raw']
        ev=[]
        for q in quotes:
            pos=b.find(q);assert pos>=0,(seq,q)
            ev.append(dict(quote=q,start=pos,end=pos+len(q)))
        checks={k:True for k in CRITERIA}
        for k,v in issues.items():checks[CODES[k]]=None if v.startswith('UNVERIFIED:') else False
        if decision=='accept':assert all(checks.values())
        output.append(dict(sequence=seq,parent_document_id=r['original_work_id'],candidate_document_id=r['document_id'],decision=decision,observation=observation,checks=checks,issues={CODES[k]:v for k,v in issues.items()},evidence=ev,source_card_coverage_note=card_note,source_grade=r['grade'],source_genre=r['genre'],title=r['title'],grade_unchanged=True,complete_long_form_certification=False,full_original_and_edited_candidate=r,full_candidate_sha256=dig(r),actual_job_before_after_diff_read=True,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds'),review_identity='independent AI agent; not original/local editor; not expert or student eval',source_original_changed=False,this_review_created_edits=False,query_review_pass=None,student_codec_stop_gate=None,training_ready=False,deployment=False))
    (OUT/'receipts').mkdir(exist_ok=True)
    with (OUT/'receipts'/f'{batch}.jsonl').open('x',encoding='utf8') as f:
        for r in output:f.write(canon(r)+'\n')
    print(canon(dict(batch=batch,rows=len(output),decisions={k:sum(r['decision']==k for r in output) for k in ['accept','minor','quarantine']})))

if __name__=='__main__':prepare()
