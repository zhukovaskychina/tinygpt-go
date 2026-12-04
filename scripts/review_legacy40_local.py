"""Freeze manually full-read local-only reviews; never upload, edit source, or judge by code."""
import argparse
import datetime
import difflib
import hashlib
import json
from pathlib import Path

BASE = Path('data/balanced-writing-v1/legacy40-comprehensive-independent-local-v1')
TAGS = ['【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】']


def sha(v):
    return hashlib.sha256(v if isinstance(v, bytes) else v.encode('utf-8')).hexdigest()


def canonical(v):
    return sha(json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(',', ':')))


def replay(body, operations):
    for op in operations:
        assert sha(body) == op['before_body_sha256']
        offset = op['apply_current_offset']
        assert body[offset:offset + len(op['before'])] == op['before']
        body = body[:offset] + op['after'] + body[offset + len(op['before']):]
        assert sha(body) == op['after_body_sha256']
    return body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch', type=int, choices=[1, 2], required=True)
    args = parser.parse_args()
    inputs = BASE / 'inputs.actual40.local-only.jsonl'
    assert sha(inputs.read_bytes()) == '584a06a26db6bf9e6da3bfb169f08020d4e33732a6e0ea60a8fc4100fbff01b8'
    rows = [json.loads(x) for x in inputs.read_text(encoding='utf-8').splitlines()]
    selected = [x for x in rows if x['planned_batch'] == args.batch]
    assert len(selected) == 20
    notes = json.loads((BASE / f'notes.{"first20" if args.batch == 1 else "last20"}.local-only.json').read_text(encoding='utf-8'))
    jobs_path = Path('data/balanced-writing-v1/legacy-plain200-v4/frozen/jobs.upload.jsonl')
    assert sha(jobs_path.read_bytes()) == '95634efadf01a918ac020db453365c1e5d5c38746f1ad0c672cb849a6a940505'
    jobs_lines = jobs_path.read_text(encoding='utf-8').splitlines()
    receipts = []
    now = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    for item in selected:
        row = item['candidate']
        cp = Path(item['candidate_file'])
        assert sha(cp.read_bytes()) == item['candidate_file_sha256']
        actual = json.loads(cp.read_text(encoding='utf-8').splitlines()[item['candidate_line'] - 1])
        assert actual == row and canonical(row) == item['candidate_canonical_row_sha256']
        source = row['source_identity_local_pointer']
        sp = Path(source['file'])
        assert sha(sp.read_bytes()) == source['file_sha256']
        actual_source = json.loads(sp.read_text(encoding='utf-8').splitlines()[source['line'] - 1])
        assert actual_source == item['source_frozen_row'] and canonical(actual_source) == source['row_sha256']
        job_line = jobs_lines[item['source_line'] - 1]
        job = json.loads(job_line)
        assert canonical(job) == row['source_job_sha256']
        assert job['prompt'].split('原文：\n', 1)[1] == row['original_body'] == actual_source['teacher_body']
        assert job['metadata']['source_grade'] == row['source_grade'] == actual_source['source_grade']
        assert sha(row['original_body']) == row['original_body_sha256']
        assert sha(row['body_raw']) == row['body_raw_sha256']
        assert replay(row['original_body'], row['operations']) == row['body_raw']
        from_label, to_label = ('original', 'editor-v2') if 'prior_candidate_file' in row else ('deidentified-legacy-source', 'faithful-local-editorial-candidate')
        assert row['full_unified_diff'] == ''.join(difflib.unified_diff(row['original_body'].splitlines(keepends=True), row['body_raw'].splitlines(keepends=True), fromfile=from_label, tofile=to_label))
        if 'prior_candidate_file' in row:
            pp = cp.parent / row['prior_candidate_file']
            assert sha(pp.read_bytes()) == row['prior_candidate_file_sha256']
            prior = [json.loads(x) for x in pp.read_text(encoding='utf-8').splitlines() if json.loads(x)['upload_source_line_one_based'] == item['source_line']]
            assert len(prior) == 1 and canonical(prior[0]) == row['prior_candidate_row_sha256']
            assert prior[0]['body_raw'] == row['prior_candidate_body']
            assert replay(row['original_body'], row['prior_editor_operations']) == row['prior_candidate_body']
            assert replay(row['prior_candidate_body'], row['operations_from_prior']) == row['body_raw']
            assert row['full_unified_diff_from_prior'] == ''.join(difflib.unified_diff(row['prior_candidate_body'].splitlines(keepends=True), row['body_raw'].splitlines(keepends=True), fromfile='editor-v1', tofile='editor-v2'))
        verdict, genre, note, quotes = notes[str(item['source_line'])]
        evidence = []
        for quote in quotes:
            start = row['body_raw'].index(quote)
            evidence.append({'source': 'current_body', 'quote': quote, 'start': start, 'end': start + len(quote)})
        assert not any(tag in row['body_raw'] for tag in TAGS)
        receipts.append({
            'review_sequence': item['review_sequence'], 'source_line': item['source_line'],
            'parent_document_id': row['parent_document_id'], 'source_grade': row['source_grade'],
            'source_grade_unchanged_not_reader_or_author_age_certification': True,
            'actual_genre': genre, 'source_declared_scope': 'not supplied as a formal complete-work contract; source grade/title retained',
            'observed_text_scope': 'full current text and full source read; source-based local editorial version, not a new work',
            'reviewer': 'comprehensive_trainer AI; non-editor full-text review; not expert, blind, or model capability score',
            'reviewed_at': now, 'faithful_editorial_changes_accepted': True,
            'current_text_judgment': verdict, 'review_note': note, 'evidence': evidence,
            'source_job_file': str(jobs_path), 'source_job_file_sha256': sha(jobs_path.read_bytes()),
            'source_job_line': item['source_line'], 'source_job_raw_line_sha256': sha(job_line), 'source_job_canonical_row_sha256': canonical(job),
            'candidate_file': str(cp), 'candidate_file_sha256': item['candidate_file_sha256'],
            'candidate_line': item['candidate_line'], 'candidate_canonical_row_sha256': canonical(row),
            'input_snapshot_file_sha256': sha(inputs.read_bytes()), 'input_snapshot_line': item['review_sequence'],
            'input_snapshot_canonical_row_sha256': canonical(item), 'index_ref': item['index_ref'],
            'source_identity_local_pointer': source, 'full_current_candidate_including_original_and_operations': row,
            'original_body_sha256': row['original_body_sha256'], 'current_body_sha256': row['body_raw_sha256'],
            'full_original_current_and_edit_chain_read': True, 'all_operations_and_prior_chain_replayed': True,
            'no_six_task_labels_in_current_text': True, 'image_input_or_visual_accuracy_certified': False,
            'final_student_natural_query_pair_reviewed': False,
            'privacy_and_held_names_and_global_independence_and_encoder_and_exposure_gates_pending': True,
            'local_only': True, 'not_for_gpu_or_external_upload': True,
            'source_license': row['license'], 'source_attribution': row['source_attribution'],
            'source_content_not_independently_established_real_world_truth': True,
            'new_parent_count': 0, 'training_ready': False, 'deployment': False,
        })
    out = BASE / f'batch{args.batch}-actual20'
    out.mkdir(exist_ok=False)
    rp = out / 'reviews.actual20.local-only.jsonl'
    rp.write_text(''.join(json.dumps(x, ensure_ascii=False, sort_keys=True) + '\n' for x in receipts), encoding='utf-8')
    counts = {v: sum(x['current_text_judgment'] == v for x in receipts) for v in sorted({x['current_text_judgment'] for x in receipts})}
    summary = {'finished_at': now, 'actual_full_original_current_chain_reviews': 20, 'faithful_editorial_changes_accepted': 20,
               'current_text_judgments': counts, 'source_lines': [x['source_line'] for x in receipts],
               'reviews_sha256': sha(rp.read_bytes()), 'not_course_or_complete_work_or_visual_approval': True,
               'new_parent_count': 0, 'local_only': True, 'not_for_gpu_or_external_upload': True, 'training_ready': False, 'deployment': False}
    (out / 'summary.actual20.local-only.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
