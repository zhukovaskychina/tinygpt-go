"""Bind explicitly authored one-question candidates to current v8 raw bodies.

CPU/data only. No body edits, implicit approval, GPU, or final Go adapter choice.
"""
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'data/balanced-writing-v1/body-batch-v8'
SOURCE = BASE / 'current-body-reviewed183-index-v1/parents.actual183.body-version-index.jsonl'
EXPECTED = '2c01f97709cce72550d3630382357e4a8529fbdf29c3775815a57d43eb52c8d3'
AUTHOR = BASE / 'natural-query183-current-candidate-v1/author-parts'
CACHE = {}
TAGS = ('【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】')


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def read(path, expected=None):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    key = str(path.resolve())
    if key not in CACHE:
        payload = path.read_bytes()
        text = payload.decode('utf-8')
        CACHE[key] = dict(path=str(path.resolve().relative_to(ROOT)), sha256=sha(payload),
                          data=json.loads(text) if path.suffix == '.json' else [json.loads(line) for line in text.splitlines()])
    entry = CACHE[key]
    if expected:
        assert entry['sha256'] == expected, (path, expected, entry['sha256'])
    return entry['data']


def ref_row(ref):
    values = read(ref['path'], ref['sha256'])
    row = values[ref['line'] - 1]
    assert sha(canon(row)) == ref['canonical_row_sha256'], ref
    return row


def strings(node):
    if isinstance(node, dict):
        for child in node.values():
            yield from strings(child)
    elif isinstance(node, list):
        for child in node:
            yield from strings(child)
    elif isinstance(node, str):
        yield node


def main(first, last, directory):
    directory = Path(directory).resolve()
    assert not directory.exists(), 'new frozen batch only'
    current = read(SOURCE, EXPECTED)
    decisions = {}
    author_sources = []
    for path in sorted(AUTHOR.glob('part*.json')):
        values = read(path)
        if not any(first <= item['position'] <= last for item in values):
            continue
        author_sources.append(dict(path=str(path.relative_to(ROOT)), sha256=sha(path.read_bytes())))
        for item in values:
            if first <= item['position'] <= last:
                assert item['position'] not in decisions
                decisions[item['position']] = item
    assert sorted(decisions) == list(range(first, last + 1))
    correction_file = AUTHOR / 'corrections.literal-quotes-v2.json'
    applied_corrections = []
    if correction_file.exists():
        for correction in read(correction_file):
            if correction['position'] not in decisions:
                continue
            decision = decisions[correction['position']]
            assert decision['parent_document_id'] == correction['parent_document_id']
            assert decision['quotes'].count(correction['before_quote']) == 1
            decision['quotes'] = [correction['after_quote'] if quote == correction['before_quote'] else quote for quote in decision['quotes']]
            applied_corrections.append(correction)
    forbidden = read(ROOT / 'data/balanced-writing-v1/plan/forbidden_entities.json')
    output, hold = [], []
    for position in range(first, last + 1):
        row, decision = current[position - 1], decisions[position]
        identity = row['parent_document_id']
        assert identity == decision['parent_document_id'] == row['source_job']['metadata']['original_work_id']
        assert sha(canon(row['source_job'])) == row['source_job_canonical_sha256']
        raw = row['raw_body']
        assert sha(raw) == row['raw_body_sha256'] == row['approved_raw_body_sha256']
        selected = ref_row(row['selected_artifact'])
        assert raw in set(strings(selected)), identity
        approval = ref_row(row['inherited_fulltext_approval'])
        assert sha(raw) in set(strings(approval)) and approval['decision'] == 'accept', identity
        if 'explicit_final' in row['source_generation_ref']:
            final = ref_row(row['source_generation_ref']['explicit_final'])
            job = ref_row(row['source_generation_ref']['job'])
            assert sha(canon(job)) == row['source_job_canonical_sha256']
            assert final['job_id'] == identity
            stop = dict(source=row['source_generation_ref'], finish_reason=final['finish_reason'],
                        observed_stop_token_id=final.get('observed_stop_token_id'),
                        original_raw_file_sha256=final['original_raw_file_sha256'],
                        extraction=final['extraction'], teacher_thought_excluded=True,
                        original_teacher_final_sha256=sha(final['explicit_final_text']))
        else:
            generation = ref_row(row['source_generation_ref'])
            actual = generation['raw']
            assert actual['job_id'] == identity
            stop = dict(source=row['source_generation_ref'], finish_reason=actual['finish_reason'],
                        observed_stop_token_id=actual.get('observed_stop_token_id'),
                        effective_eos_token_ids=actual.get('effective_eos_token_ids'),
                        source_raw_file=generation['source_raw_file'],
                        source_raw_file_sha256=generation['source_raw_file_sha256'],
                        original_teacher_final_sha256=sha(actual['raw_text']))
        assert stop['finish_reason'] == 'eos'
        query = decision.get('query')
        common = dict(position_in_current183=position, parent_document_id=identity, original_work_id=identity,
                      grade=row['grade'], grade_basis=row['grade_basis'], genre=row['genre'],
                      artifact_scope=row['artifact_scope'], scope_basis=row['scope_basis'],
                      current_selected_title=row['selected_title'], source_plan_title=row['source_plan_title'],
                      selected_body_version=row['selected_version'], body_raw=raw, body_raw_sha256=sha(raw),
                      source_current_index=dict(file=str(SOURCE.relative_to(ROOT)), file_sha256=EXPECTED,
                                                line=position, canonical_row_sha256=sha(canon(row))),
                      selected_artifact=row['selected_artifact'], current_raw_body_prior_approval=row['inherited_fulltext_approval'],
                      metadata_only_approval_inheritance=row['metadata_only_inheritance'],
                      source_job=row['source_job'], source_job_canonical_sha256=row['source_job_canonical_sha256'],
                      source_card_target=row['source_job']['metadata'], teacher_stop_evidence=stop,
                      selected_body_is_unchanged_from_current183=True,
                      selected_current_body_differs_from_original_teacher_final=sha(raw) != stop['original_teacher_final_sha256'],
                      historical_flattened_body=row['historical_flattened_body'],
                      historical_flattened_body_sha256=row['historical_flattened_body_sha256'],
                      historical_flattening_equals_newline_only=row['historical_flattening_equals_newline_only'],
                      prospective_newline_only_body_sha256=row['prospective_newline_only_body_sha256'],
                      no_student_body_adapter_chosen_here=True, no_Go_encoding_or_stop_approval_claimed=True,
                      query_author='legacy_review AI; may be prior body editor; not independent approver of this new question',
                      query_author_actual_current_full_raw_body_and_card_read=True,
                      body_semantic_approval_is_exact_prior_receipt_not_this_author_recertification=True,
                      question_semantic_review_pass=False, independent_query_body_review_required=True,
                      new_body_edits=0, new_parent_count=0, training_ready=False, deployment=False,
                      global_split_and_near_duplicate_pass=False, exposure_frozen=False,
                      split='pending final group split; opened construction data, not blind',
                      reviewed_or_authored_at=datetime.now().astimezone().isoformat())
        if query is None:
            hold.append(dict(common, reason=decision['note']))
            continue
        assert not any(tag in query + raw for tag in TAGS)
        assert not any(c in query for c in ('\r', '\n', '\ufffd'))
        assert not any(name in query + raw for name in forbidden)
        quotes = []
        for quote in decision['quotes']:
            assert quote in raw, (position, quote)
            offset = raw.index(quote)
            quotes.append(dict(quote=quote, start=offset, end=offset + len(quote)))
        titles = re.findall('《([^》]+)》', query)
        output.append(dict(common, query_id=identity + '-current-natural-q1', question=query,
                           question_sha256=sha(query), actual_query_titles=titles,
                           source_title_in_question=row['selected_title'] in titles,
                           title_or_card_difference_note=decision.get('title_difference', decision['note']),
                           question_authoring_note=decision['note'], literal_body_support=quotes,
                           original_body_not_injected_as_user_prompt=True,
                           external_story_or_book_fulltext_not_required_by_this_question=True,
                           messages_not_constructed_until_final_adapter_selection=True))
    for key, entry in CACHE.items():
        assert sha(Path(key).read_bytes()) == entry['sha256']
    directory.mkdir(parents=True)
    artifacts = {}
    for name, values in (('questions.actual.candidate.jsonl', output), ('holds.actual.jsonl', hold)):
        path = directory / name
        with path.open('x', encoding='utf-8', newline='\n') as stream:
            for row in values:
                stream.write(canon(row) + '\n')
        artifacts[name] = dict(rows=len(values), sha256=sha(path.read_bytes()))
    manifest = dict(source_index_sha256=EXPECTED, original_positions_inclusive=[first, last],
                    actual_current_body_and_card_fulltext_read=last-first+1, query_candidate_rows=len(output),
                    body_Q_incompatible_holds=len(hold), one_question_per_parent=True,
                    unique_parents=len({row['parent_document_id'] for row in output}),
                    grade_counts=dict(Counter(str(row['grade']) for row in output)),
                    body_content_changed=0, task_marker_CR_LF_in_questions=0, task_marker_CR_in_current_raw_body=0,
                    teacher_finish_reason_eos=len(output)+len(hold),
                    teacher_EOS_not_student_stop_or_encoder_approval=True,
                    archived_receipt_identity_and_raw_SHA_mechanically_verified=True,
                    question_independent_approval_count=0, author_specs=author_sources,
                    literal_quote_transcription_corrections=applied_corrections,
                    artifacts=artifacts, no_GPU_no_training_no_external_API=True,
                    old1939_not_opened_or_edited_by_this_task=True, new_parent_count=0,
                    training_ready=False, deployment=False, finished_at=datetime.now().astimezone().isoformat())
    with (directory / 'manifest.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    with (directory / 'source-file-inventory.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps([{k: v for k, v in entry.items() if k != 'data'} for entry in CACHE.values()], ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == '__main__':
    main(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
