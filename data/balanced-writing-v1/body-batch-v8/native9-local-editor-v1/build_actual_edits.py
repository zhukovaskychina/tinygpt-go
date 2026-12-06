"""Apply explicit local edits to9 observed finals. Outputs are unreviewed new candidates."""
import difflib,hashlib,json,re
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'native24-independent-review-v1'
def can(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(v):return hashlib.sha256(v.encode('utf-8') if isinstance(v,str) else v).hexdigest()
def rows(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
def char_diff(before,after):
    return [dict(kind=tag,before_start=i,before_end=j,after_start=k,after_end=l,before=before[i:j],after=after[k:l])
        for tag,i,j,k,l in difflib.SequenceMatcher(a=before,b=after,autojunk=False).get_opcodes() if tag!='equal']
def write_new(name,items):
    with (HERE/name).open('x',encoding='utf-8',newline='\n') as f:f.write(''.join(can(d)+'\n' for d in items))
def main():
    bp=SOURCE/'bodies.reviewed-candidate.jsonl';rp=SOURCE/'reviews.jsonl'
    assert sha(bp.read_bytes())=='fc6205c97251586cb2aa2462fc04704b422e90197a0cccbe1d4edfe9961adeaf'
    assert sha(rp.read_bytes())=='474099f757b3c2114a59c4c73a1213f2a380e3175b8f050caf43a91fc5599a60'
    docs={d['document_id']:d for d in rows(bp)};reviews={r['document_id']:r for r in rows(rp)}
    edits=json.loads((HERE/'authored-local-edits.json').read_text(encoding='utf-8'))
    assert set(edits)=={k for k,r in reviews.items() if r['decision']=='minor_edit'} and len(edits)==9
    forbidden=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf-8'))['forbidden_entities']
    labels=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'];candidates=[];diffs=[]
    for key,changes in edits.items():
        source=docs[key];review=reviews[key];before_raw=source['body_raw_explicit_final'];before=source['body']
        assert sha(before)==source['body_sha256']==review['flattened_body_sha256']
        assert sha(before_raw)==source['explicit_final_sha256']==review['body_sha256']
        raw=before_raw;operations=[]
        for e in changes:
            assert raw.count(e['before'])==1,(key,e['before'])
            start=raw.index(e['before']);previous=raw
            raw=raw[:start]+e['after']+raw[start+len(e['before']):]
            operations.append(dict(**e,before_raw_start=start,before_raw_end=start+len(e['before']),
                before_intermediate_raw_sha256=sha(previous),after_intermediate_raw_sha256=sha(raw)))
        body=''.join(raw.split())
        assert body!=before and not any(s in body+source['title'] for s in labels+forbidden)
        new_id=key+'-native-minor-editor-v1'
        ledger=dict(document_id=new_id,parent_document_id=key,original_work_id=key,grade=source['grade'],genre=source['genre'],
            artifact_scope=source['artifact_scope'],title=source['title'],
            source_body=before,source_explicit_final=before_raw,source_body_sha256=sha(before),source_explicit_final_sha256=sha(before_raw),
            edited_body=body,edited_body_raw_editorial=raw,edited_body_sha256=sha(body),edited_raw_editorial_sha256=sha(raw),
            source_candidate_file=str(bp.relative_to(ROOT)),source_candidate_file_sha256=sha(bp.read_bytes()),source_candidate_row_sha256=sha(can(source)),
            source_review_file=str(rp.relative_to(ROOT)),source_review_file_sha256=sha(rp.read_bytes()),source_review_receipt=review,
            source_review_receipt_sha256=sha(can(review)),operations=operations,
            actual_complete_character_diff=char_diff(before,body),actual_complete_raw_character_diff=char_diff(before_raw,raw),
            complete_body_unified_diff='\n'.join(difflib.unified_diff([before],[body],fromfile='original_explicit_final_flattened',tofile='new_editorial_body',lineterm='')),
            complete_raw_unified_diff=''.join(difflib.unified_diff(before_raw.splitlines(keepends=True),raw.splitlines(keepends=True),fromfile='original_explicit_final',tofile='new_editorial_draft')),
            editing_scope='Explicit local synthetic prose correction, including necessary causal action/pronoun disambiguation; NOT unchanged original teacher pass',
            editor='Codex /root/essay_scale AI; editor of new9, not independent reviewer of own edits',
            new_independent_work_increment=0,independent_full_source_edited_body_and_diff_review_required=True,
            independent_review_pass=False,training_ready=False,deployment=False)
        diffs.append(ledger)
        candidates.append(dict(document_id=new_id,parent_document_id=key,original_work_id=key,grade=source['grade'],
            grade_basis='preserved target reading/writing grade, not inferred protagonist age',genre=source['genre'],artifact_scope=source['artifact_scope'],
            title=source['title'],body=body,body_sha256=sha(body),body_raw=raw,
            body_raw_is_editorial_draft_not_teacher_output=True,paragraphs_raw=[p.strip() for p in re.split(r'\n\s*\n',raw) if p.strip()],
            source_body_sha256=sha(before),source_explicit_final_sha256=sha(before_raw),source_candidate_file_sha256=sha(bp.read_bytes()),
            source_review_file_sha256=sha(rp.read_bytes()),source_parent_raw_receipt_sha256=review['source_parent_raw_receipt_sha256'],
            source_teacher_raw_file_sha256=review['source_raw_file_sha256'],source_job_sha256=review['job_sha256'],source_input_sha256=review['input_sha256'],
            scope_policy_sha256=review['scope_policy_sha256'],source_current_stage='original explicit final had minor_edit decision; frozen receipt retained',
            editorial_diff_row_sha256=sha(can(ledger)),editor=ledger['editor'],editing_scope=ledger['editing_scope'],
            source_grade_scope_parent_unchanged=True,source_teacher_raw_and_thought_untouched=True,new_independent_work_increment=0,
            body_review_pass=False,independent_review_pass=False,final_query_review_pass=False,
            stage='new edited candidate pending root independent full-text review',split='pending prior native-final split freeze',
            student_go_stop_observed=False,training_ready=False,deployment=False))
    write_new('bodies.candidate.jsonl',candidates);write_new('full-source-and-diffs.jsonl',diffs)
    unchanged=[dict(document_id=k,body_sha256=d['body_sha256'],explicit_final_sha256=d['explicit_final_sha256']) for k,d in docs.items() if reviews[k]['decision']=='accept']
    assert len(unchanged)==15;write_new('original15-accepted-unchanged.index.jsonl',unchanged)
    manifest=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),source_original24=24,selected_minor=9,new_edited_candidates=9,
        new_independent_works=0,unmodified_original_accepts=15,source_body_file_sha256=sha(bp.read_bytes()),source_review_file_sha256=sha(rp.read_bytes()),
        authored_edits_sha256=sha((HERE/'authored-local-edits.json').read_bytes()),operations=sum(len(v) for v in edits.values()),
        actual_source_and_new_body_full_texts_and_character_diffs_retained=True,source_raw_and_receipts_unchanged=True,
        source_grade_scope_parent_preserved=True,all_literal_changes_found_exactly_once=True,
        body_before_characters=sum(len(d['source_body']) for d in diffs),body_after_characters=sum(len(d['edited_body']) for d in diffs),
        all_six_task_marker_hits=0,forbidden640_hits=0,independent_new_body_approvals=0,editor_is_not_own_independent_reviewer=True,
        semantic_quality_not_certified_by_edit_replay=True,gpu_calls=0,student_training_performed=False,training_ready=False,deployment=False,
        outputs={name:sha((HERE/name).read_bytes()) for name in ['bodies.candidate.jsonl','full-source-and-diffs.jsonl','original15-accepted-unchanged.index.jsonl']})
    with (HERE/'manifest.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(can(manifest));print('manifest_sha256='+sha((HERE/'manifest.json').read_bytes()))
if __name__=='__main__':main()
