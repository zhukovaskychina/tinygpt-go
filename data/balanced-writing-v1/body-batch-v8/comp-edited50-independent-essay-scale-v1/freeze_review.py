import collections
import datetime
import difflib
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[4]
OUT = pathlib.Path(__file__).resolve().parent
CAND = ROOT / 'data/balanced-writing-v1/body-batch-v8/qwen35-omp1-last76-independent-v1/editor-candidates-v2/bodies.actual50.candidate.jsonl'
SRC = ROOT / 'out/balanced-course-training-20261203/teacher-service-v5-omp1-control/writing152-completed-evidence-v1'
JOBS = SRC / 'jobs.jsonl'
RAW = SRC / '0002_writing_v8_remaining152.raw.jsonl'
POLICY = ROOT / 'data/balanced-writing-v1/scope-v2/contract.json'
MARKERS = ['【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】']
RUBRIC = ['topic_alignment', 'age_appropriate', 'perspective_consistent', 'causal_coherence', 'numbers_consistent', 'complete_ending', 'no_repetition', 'language_correct', 'facts_constraints', 'privacy_safe', 'genre_appropriate']

def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def sha(x):
    return hashlib.sha256(x.encode('utf8') if isinstance(x, str) else x).hexdigest()

def rows(path):
    return [json.loads(x) for x in path.read_text(encoding='utf8').splitlines()]

def write(name, value, jsonl=False):
    path = OUT / name
    assert not path.exists(), path
    text = ''.join(canonical(x) + '\n' for x in value) if jsonl else json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n'
    path.write_text(text, encoding='utf8', newline='\n')
    return sha(path.read_bytes())

def main():
    assert sha(CAND.read_bytes()) == 'ac66386048e0b660fc6b9906fe1250ba1cb9bf539ccea2e169f6fcd61c82c21f'
    assert sha(JOBS.read_bytes()) == '18a6ebd436274e8b100b220244918e18cb4c918f1f043fbaceb4769b0e2c8229'
    assert sha(RAW.read_bytes()) == 'bb4a554ac8464000f8bfc42958deca4a458b8d06c034ed15d12eb03fd2ab50cb'
    assert sha(POLICY.read_bytes()) == '9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd'
    candidates = rows(CAND)
    jobs = {x['id']: x for x in rows(JOBS)}
    raw = {x['job_id']: x for x in rows(RAW)}
    notes = sum((rows(p) for p in sorted(OUT.glob('authored-notes.*.jsonl'))), [])
    assert len(candidates) == len(notes) == 50
    forbidden = json.loads((ROOT / 'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf8'))['forbidden_entities']
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat()
    receipts, audits, full_inputs = [], [], []
    for index, (x, n) in enumerate(zip(candidates, notes), 1):
        parent = x['parent_document_id']
        assert n['index'] == index and n['parent'] == parent
        job, original = jobs[parent], raw[parent]
        before, after = x['source_body'], x['edited_body']
        assert original['raw_text'] == before
        assert sha(before) == x['source_body_sha256']
        assert sha(after) == x['edited_body_sha256']
        assert original['input_sha256'] == sha(canonical({k: job[k] for k in ['system', 'prompt']}))
        assert original['job_sha256'] == sha(canonical(job))
        assert (job['metadata']['grade'], job['metadata']['genre']) == (x['source_grade'], x['source_genre'])
        replay = before
        for op in x['explicit_operations']:
            assert op['before'] and replay.count(op['before']) == 1, (parent, op)
            replay = replay.replace(op['before'], op['after'], 1)
        assert replay == after
        actual_diff = [dict(tag=t, source_start=a, source_end=b, edited_start=c, edited_end=d, source_text=before[a:b], edited_text=after[c:d]) for t,a,b,c,d in difflib.SequenceMatcher(None,before,after,autojunk=False).get_opcodes() if t != 'equal']
        assert actual_diff == x['character_diff']
        assert not any(m in after for m in MARKERS)
        assert not any(name in after for name in forbidden)
        evidence = []
        for quote in n['quotes']:
            assert quote in after, (parent, quote)
            start = after.index(quote)
            evidence.append(dict(quote=quote,start=start,end=start+len(quote)))
        rubric = {k: k not in n.get('failed_rubric', []) for k in RUBRIC}
        accepted = n['decision'] == 'accept'
        issues = [] if accepted else [dict(severity='minor', affected_rubric=n['failed_rubric'], reason=n['reason'], evidence=evidence, requested_followup=n['requested_followup'])]
        receipt = dict(document_id=parent+'-comp-editor-v2', parent_document_id=parent, original_work_id=parent,
            sequence=x['sequence'], grade=x['source_grade'], grade_basis='actual writing/reading target; not narrator age',
            title=x['source_title'], requested_genre=x['source_genre'], actual_genre=x['source_genre'],
            artifact_scope='完整叙事/描写习作', fragment_only=False, complete_for_declared_scope=accepted,
            body_sha256=sha(after), body_sha_policy='exact edited_body UTF8 including raw paragraph breaks',
            flattened_body_sha256=sha(''.join(after.splitlines())), source_body_sha256=sha(before),
            source_file=str(CAND.relative_to(ROOT)).replace('\\','/'), source_file_sha256=sha(CAND.read_bytes()),
            source_row_sha256=sha(canonical(x)), actual_jobs_file_sha256=sha(JOBS.read_bytes()),
            actual_raw_file_sha256=sha(RAW.read_bytes()), actual_job_row_sha256=sha(canonical(job)),
            actual_raw_row_sha256=sha(canonical(original)), source_card_sha256=job['metadata']['source_card_sha256'],
            input_sha256=original['input_sha256'], job_sha256=original['job_sha256'],
            scope_policy_sha256=sha(POLICY.read_bytes()), original_paragraphs_preserved=True,
            reviewer='Codex /root/essay_scale AI; independent of Qwen3.5 prose and comprehensive_trainer editor; authored source cards; not blind, human, or expert certification',
            independent_of_teacher=True, independent_of_editor=True, source_card_author=True,
            reviewed_at=now, reviewed_full_original_and_edited_body=True, reviewed_actual_full_source_card=True,
            reviewed_all_explicit_operations_and_actual_character_diff=True, prior_editor_verdict_not_used_as_content_proof=True,
            decision=n['decision'], body_review_pass=accepted, reason=n['reason'], literal_evidence=evidence,
            rubric=rubric, issues=issues, edit_classification=n.get('edit_classification','explicit synthetic local editorial revision; no unchanged-original approval'),
            source_coverage_note=n.get('source_coverage_note','Semantic title/topic consistent; this body acceptance does not certify literal satisfaction of every card detail.'),
            derived_task_constraint=n.get('derived_task_constraint'),
            teacher_original_finish_reason=original['finish_reason'], teacher_original_stop_token_id=original.get('observed_stop_token_id'),
            student_single_paragraph_conversion='pending separate export/encoding guard', student_go_stop_observed=False,
            query_review_status='pending; no final query supplied in this edited50 review',
            qa_review_status='pending', outline_review_status='pending', material_review_status='pending',
            split='pending final course freeze', plot_independence='pending actual whole-corpus text/plot grouping',
            new_parent_increment=0, training_ready=False, deployment=False)
        receipts.append(receipt)
        audits.append(dict(parent_document_id=parent, exact_teacher_raw_source_match=True, input_hash_valid=True,
            job_hash_valid=True, source_and_edited_body_hash_valid=True, explicit_operations_unique_and_replayed=True,
            full_character_diff_valid=True, grade_genre_preserved=True, task_marker_occurrences=0,
            forbidden640_name_occurrences=0, body_nonwhitespace_characters=len(''.join(after.split())),
            raw_paragraph_count=len([p for p in after.split('\n\n') if p.strip()])))
        full_inputs.append(dict(parent_document_id=parent, actual_card=job['metadata']['content_brief'],
            actual_job=job, actual_raw=original, candidate=x, review=receipt))
    files = {}
    files['reviews.actual50.jsonl'] = write('reviews.actual50.jsonl', receipts, True)
    files['mechanical-audit.actual50.jsonl'] = write('mechanical-audit.actual50.jsonl', audits, True)
    files['full-source-and-review.actual50.jsonl'] = write('full-source-and-review.actual50.jsonl', full_inputs, True)
    files['external-fact-checks.json'] = write('external-fact-checks.json', {'body-v8-plain-0080': {'claim_checked':'Amazon basin broadly in northern South America and near/crossing equator; not every fictional globe feature', 'primary_sources':['https://science.nasa.gov/earth/earth-observatory/topography-of-south-america-3581/','https://science.nasa.gov/earth/earth-observatory/introduction-to-the-large-scale-biosphere-atmosphere-experiment-in-amazonia/'], 'access_note':'Primary NASA search passages support broad location; NOAA indexed search passage also seen but full page blocked by bot gate. This does not verify fictional legend/tree/species or classify every globe.'}})
    files['summary.json'] = write('summary.json', dict(reviewed_at=now, body_candidates=50,
        decisions=dict(collections.Counter(r['decision'] for r in receipts)),
        accepted_body_candidates=49, accepted_complete_scope=49, accepted_G4_6_complete_scope=49,
        accepted_fragments=0, pending_minor=1, new_parent_increment=0,
        source_grade_counts=dict(collections.Counter(str(r['grade']) for r in receipts)),
        observed_body_characters=dict(min=min(x['body_nonwhitespace_characters'] for x in audits),max=max(x['body_nonwhitespace_characters'] for x in audits)),
        accepted_final_queries=0, accepted_teaching_documents=0, student_go_stop_tested=False,
        independent_works_count='not established by these50 parent IDs alone', split='pending', training_ready=False,
        reviewer='independent AI prose/edit review; also source card author; not human/expert/blind', files=files))
    write('manifest.json',dict(created_at=now, source_sha256=sha(CAND.read_bytes()), actual_jobs_sha256=sha(JOBS.read_bytes()),
        actual_raw_sha256=sha(RAW.read_bytes()), policy_sha256=sha(POLICY.read_bytes()), files=files, deployment=False, training_ready=False))
    print(json.dumps(files, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
