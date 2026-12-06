"""Freeze authored full-prose judgments; validate artifacts, never infer quality from checks."""
import collections
import difflib
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent

def sha(value):
    return hashlib.sha256(value.encode('utf-8') if isinstance(value, str) else value).hexdigest()

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]

def single(value):
    return ''.join(value.split())

def write_new(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as handle:
        handle.write(value)

def run():
    paths = {
        'candidates': ROOT/'data/balanced-writing-v1/body-batch-v7/minor80-editor-v1/bodies.candidate.jsonl',
        'edits': ROOT/'data/balanced-writing-v1/body-batch-v7/minor80-editor-v1/edits.actual.jsonl',
        'queries': ROOT/'data/balanced-writing-v1/body-batch-v7/minor80-natural-query-v1/queries.candidate.jsonl',
        'originals': ROOT/'out/balanced-course-training-20261203/writing-v7-200-parsed-v1/bodies.candidate.jsonl',
        'policy': ROOT/'data/balanced-writing-v1/scope-v2/contract.json',
        'forbidden': ROOT/'out/course-expansion-20261203/composition-inputs.json',
        'authored': HERE/'authored-review-decisions.json',
    }
    expected = {
        'candidates': '5e859f0019b80b0ce353f4925c904cef48f011f982de34d7ae18422d4c0a3897',
        'edits': '7e2921446418f0e97b3a8e63945ff7b80db2afb09c0202886e5c5cfd1dba0b5a',
        'queries': '2496a0d597b8dbbfb7c0f8fb514e6ad31073d632ffdbbbad12bebc1c9da60e20',
        'originals': '59939e44b60066158391323f6ed42deae7c758e3e9287765f29dfbeda00b4aad',
        'policy': '9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd',
    }
    for key, value in expected.items():
        assert sha(paths[key].read_bytes()) == value, ('source drift', key)
    candidates = rows(paths['candidates'])
    edits = {d['document_id']: d for d in rows(paths['edits'])}
    queries = {d['document_id']: d for d in rows(paths['queries'])}
    originals = {d['document_id']: d for d in rows(paths['originals'])}
    authored = json.loads(paths['authored'].read_text(encoding='utf-8'))
    judgments = {d[0]: d for d in authored['body_decisions']}
    qjudgments = {d[0]: d for d in authored['query_decisions']}
    assert set(judgments) == set(qjudgments) == set(range(1, 80))
    forbidden = json.loads(paths['forbidden'].read_text(encoding='utf-8'))['forbidden_entities']
    assert len(forbidden) == 640
    labels = ['【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】']
    rubric_keys = ['topic_alignment', 'age_appropriate', 'perspective_consistent', 'causal_coherence',
                   'numbers_consistent', 'complete_ending', 'no_repetition', 'language_correct',
                   'facts_constraints', 'privacy_safe', 'genre_appropriate']
    issues = {
        2: ['但手机屏幕上的消息提示音迟迟没有响起。'],
        36: ['一阵风吹过，叶子又散开了', '得先从上往下扫', '按照妈妈的方法，果然效果好多了'],
        47: ['我在客厅里跟着学校的广播做操'],
        60: ['爸爸递给我一本散文选', '是一首小诗', '我提到那首小诗中的'],
    }
    finished = datetime.now().astimezone().isoformat(timespec='seconds')
    receipts, qreceipts, audits = [], [], []
    for n, doc in enumerate(candidates, 1):
        edit, query = edits[doc['document_id']], queries[doc['document_id']]
        original = originals[doc['parent_document_id']]
        prov = doc['provenance']
        assert edit['source'] == original
        assert prov['source_row_sha256'] == sha(canonical(original))
        assert doc['source_body'] == original['body'] == edit['source']['body']
        assert doc['source_body_raw'] == original['body_raw']
        assert doc['source_title'] == original['title']
        assert doc['grade'] == original['grade'] == query['grade']
        assert doc['original_work_id'] == query['original_work_id'] == doc['parent_document_id']
        assert sha(doc['body']) == doc['body_sha256'] == edit['after_body_sha256'] == query['body_sha256']
        assert sha(canonical(edit)) == doc['editorial_receipt_sha256']
        assert query['source_candidate_row_sha256'] == sha(canonical(doc))
        assert query['final_query_sha256'] == sha(query['final_query'])
        assert single(doc['body_raw']) == doc['body']
        assert single(''.join(doc['paragraphs_raw'])) == doc['body']
        body, raw, title = original['body'], original['body_raw'], original['title']
        for op in edit['operations']:
            if op['kind'] == 'explicit_title_change':
                assert title == op['before']
                title = op['after']
                continue
            assert sha(body) == op['before_body_sha256'] and sha(raw) == op['before_raw_sha256']
            assert len(op['occurrences']) == op['occurrence_count']
            for hit in sorted(op['occurrences'], key=lambda hit: hit['normalized_start'], reverse=True):
                s, t = hit['normalized_start'], hit['normalized_end']
                rs, rt = hit['raw_start'], hit['raw_end']
                assert body[s:t] == hit['before'] and raw[rs:rt] == hit['raw_before']
                body = body[:s] + hit['after'] + body[t:]
                raw = raw[:rs] + hit['raw_after'] + raw[rt:]
            assert sha(body) == op['after_body_sha256'] and sha(raw) == op['after_raw_sha256']
        assert (body, raw, title) == (doc['body'], doc['body_raw'], doc['title'])
        assert edit['complete_body_unified_diff'] == '\n'.join(difflib.unified_diff([original['body']], [body], fromfile='original_normalized_body', tofile='edited_normalized_body', lineterm=''))
        assert edit['complete_raw_unified_diff'] == ''.join(difflib.unified_diff(original['body_raw'].splitlines(keepends=True), raw.splitlines(keepends=True), fromfile='original_teacher_body_raw', tofile='editorial_body_raw'))
        assert edit['complete_title_unified_diff'] == '\n'.join(difflib.unified_diff([original['title']], [title], fromfile='original_title', tofile='edited_title', lineterm=''))
        for evidence in query['body_evidence']:
            assert body[evidence['start']:evidence['end']] == evidence['quote']
        export_text = query['final_query'] + body + title
        assert not any(name in export_text for name in forbidden)
        assert not any(label in export_text for label in labels)
        assert '\n' not in body and '\r' not in body
        _, decision, failed, note = judgments[n]
        if n == 47:
            note = '父亲受邀后才起身跟做的动作清楚；开头客厅跟着学校的广播未明确声源。宜写学校教的动作或在家播放广播操音乐，使家庭场景独立清楚。'
        rubric = {key: key != failed for key in rubric_keys}
        evidence_quotes = issues.get(n, [query['body_evidence'][0]['quote']])
        for quote in evidence_quotes:
            assert quote in body, (n, quote)
        receipt = dict(document_id=doc['document_id'], parent_document_id=doc['parent_document_id'],
            original_work_id=doc['original_work_id'], body_sha256=doc['body_sha256'],
            source_body_sha256=original['body_sha256'], source_row_sha256=sha(canonical(original)),
            source_candidates_sha256=expected['candidates'], source_edits_sha256=expected['edits'],
            source_file=str(paths['originals'].relative_to(ROOT)), source_file_sha256=expected['originals'],
            source_query_file_sha256=expected['queries'], final_query_sha256=query['final_query_sha256'],
            scope_policy_sha256=expected['policy'], actual_genre=doc['genre'], grade=doc['grade'],
            grade_basis=original['source_metadata']['grade_basis'], artifact_scope=doc['artifact_scope'],
            split=doc['split'], reviewer='Codex /root/essay_scale AI; independent of Qwen teacher and legacy_review editor; not human/expert/blind certification',
            reviewer_authored_source_cards=True, independent_of_teacher=True, independent_of_editor=True,
            reviewed_full_original_prose=True, reviewed_full_edited_prose=True,
            reviewed_complete_normalized_diff=True, complete_raw_diff_recomputed=True,
            decision=decision, accept=decision == 'accept', rubric=rubric,
            issue_or_reason=note, literal_evidence=evidence_quotes,
            final_query_review_pass=qjudgments[n][1] == 'accept',
            final_query_review_is_separate_from_body=True, body_characters=len(body),
            body_han_characters=len(re.findall(r'[\u3400-\u9fff]', body)),
            raw_paragraphs_preserved=True, go_export_single_paragraph=True,
            original_task_all_details_followed_not_required=True,
            final_prompt_matches_actual_finished_prose=qjudgments[n][1] == 'accept',
            source_grade_not_reassigned=True, source_is_synthetic_not_user_biography=True,
            editorial_scope='explicit synthetic story correction; actual diff retained; not claim source text originally correct',
            cross_corpus_plot_dedup_pending=True, formal_split_freeze_pending=True,
            qa_outline_material_not_reviewed_in_this_receipt=True,
            student_go_stop_observed=False, training_ready=False, deployment=False, reviewed_at=finished)
        receipts.append(receipt)
        qreceipts.append(dict(document_id=doc['document_id'], parent_document_id=doc['parent_document_id'],
            body_sha256=doc['body_sha256'], final_query_sha256=query['final_query_sha256'],
            source_query_row_sha256=sha(canonical(query)), source_query_file_sha256=expected['queries'],
            scope_policy_sha256=expected['policy'], decision=qjudgments[n][1],
            final_query_review_pass=qjudgments[n][1] == 'accept', reason=qjudgments[n][2],
            body_evidence=query['body_evidence'], literal_quote_offsets_verified=True,
            reviewer=receipt['reviewer'], independent_of_query_author=True,
            body_decision_is_separate=decision, training_ready=False, deployment=False, reviewed_at=finished))
        audits.append(dict(document_id=doc['document_id'], body_sha256=doc['body_sha256'],
            source_row_verified=True, body_raw_and_title_diff_recomputed=True,
            actual_edit_operations_replayed=len(edit['operations']), query_bound=True,
            quote_offsets_verified=True, forbidden_name_hits=0, task_label_hits=0))
    accept = [d for d in receipts if d['accept']]
    summary = dict(date=finished, count=len(receipts), body_decisions=dict(collections.Counter(d['decision'] for d in receipts)),
        query_decisions=dict(collections.Counter(d['decision'] for d in qreceipts)),
        accepted_scope=dict(collections.Counter(d['artifact_scope'] for d in accept)),
        accepted_grades=dict(collections.Counter(d['grade'] for d in accept)),
        accepted_splits=dict(collections.Counter(d['split'] for d in accept)),
        accepted_body_characters=sum(d['body_characters'] for d in accept),
        accepted_under300_characters=sum(d['body_characters'] < 300 for d in accept),
        accepted_atleast300_characters=sum(d['body_characters'] >= 300 for d in accept),
        accepted_han_characters=sum(d['body_han_characters'] for d in accept),
        accepted_original_parent_ids=len({d['parent_document_id'] for d in accept}),
        semantic_independent_work_count=None, formal_train_ready_works=0,
        raw_source_characters=sum(len(d['source_body']) for d in candidates),
        edited_characters=sum(len(d['body']) for d in candidates),
        source_files={k: dict(path=str(v.relative_to(ROOT)), sha256=sha(v.read_bytes())) for k,v in paths.items()},
        six_task_labels_all_positions_hits=0, forbidden640_names_hits=0,
        student_training_performed=False, student_go_stop_observed=False,
        certification='independent AI full-text review, not human/expert or blind; not teacher-quality proof',
        original_frozen_candidates_and_scores_unchanged=True,
        science_check=dict(url='https://extension.umn.edu/agriculture/crop-production/soybean/soybean-growth-stages',
            limited_use='soil-planting emergence averages not directly extrapolated to wet-paper observations; no universal timing gold derived'),
        training_ready=False, deployment=False)
    for name, value in [('reviews.jsonl',receipts), ('queries.reviews.jsonl',qreceipts), ('integrity-audit.jsonl',audits)]:
        write_new(HERE/name, ''.join(canonical(row)+'\n' for row in value))
    write_new(HERE/'summary.json', json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(canonical({k: v for k,v in summary.items() if k != 'source_files'}))
    print(canonical({name:sha((HERE/name).read_bytes()) for name in ['reviews.jsonl','queries.reviews.jsonl','integrity-audit.jsonl','summary.json']}))

if __name__ == '__main__':
    run()
