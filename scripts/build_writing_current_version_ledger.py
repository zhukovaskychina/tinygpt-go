"""CPU-only mechanical inventory of explicitly selected writing versions.

No semantic review, editing, tokenizer choice, split assignment, GPU, or training.
Original legacy1939 messages take precedence over their four adaptations.
"""
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'data/balanced-writing-v1'
OUT = BASE / 'current-writing-version-ledger-v2'
TAGS = ('【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】')
MAIN = [
    ('legacy1939', 'legacy1939-format-only-retained-v1/essays.actual1939.original-messages.jsonl', 1939),
    ('query337', 'query-fit-reviewed337-v3/pairs.actual674.reviewed-candidate.jsonl', 674),
    ('body183', 'body-batch-v8/current-body-reviewed183-index-v1/parents.actual183.body-version-index.jsonl', 183),
    ('v9first93', 'body-batch-v9/natural-query93-reviewed-v3/pairs.actual93.content-and-query-reviewed.jsonl', 93),
    ('v9second93', 'body-batch-v9/second100-natural-query93-reviewed-v3/pairs.actual93.content-and-query-reviewed.jsonl', 93),
    ('v9third91', 'body-batch-v9/third100-natural-query91-reviewed-v2/pairs.actual91.content-and-query-reviewed.jsonl', 91),
    ('v9fourth93', 'body-batch-v9/fourth100-natural-query93-reviewed-v3/pairs.actual93.content-and-query-reviewed.jsonl', 93),
    ('v10first97', 'body-batch-v10/natural-query97-reviewed-v2/pairs.actual97.content-and-query-reviewed.jsonl', 97),
    ('v10second98', 'body-batch-v10/501-600-content-and-query-reviewed98-v1/pairs.actual98.content-and-query-reviewed.jsonl', 98),
    ('v11first97', 'body-batch-v11/601-700-content-and-query-reviewed97-v1/pairs.actual97.content-and-query-reviewed.jsonl', 97),
]
CACHE = {}
PENDING = []


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode('utf-8')).hexdigest()


def canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def relative(path):
    return str(Path(path).resolve().relative_to(ROOT)).replace('\\', '/')


def read(path, expected=None):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    key = str(path)
    if key not in CACHE:
        payload = path.read_bytes()
        text = payload.decode('utf-8')
        data = json.loads(text) if path.suffix == '.json' else [json.loads(line) for line in text.splitlines() if line.strip()]
        CACHE[key] = dict(path=relative(path), bytes=len(payload), sha256=sha(payload), data=data)
    entry = CACHE[key]
    if expected:
        assert entry['sha256'] == expected, (relative(path), expected, entry['sha256'])
    return entry


def pointer(path, line, row):
    file = read(path)
    return dict(file=file['path'], file_sha256=file['sha256'], line_one_based=line,
                canonical_row_sha256=sha(canon(row)))


def row_reference(ref):
    path = ref.get('file') or ref.get('path')
    expected = ref.get('file_sha256') or ref.get('sha256')
    file = read(path, expected)
    values = file['data'] if isinstance(file['data'], list) else [file['data']]
    line = ref.get('line') or ref.get('line_one_based')
    row_hash = ref.get('canonical_row_sha256') or ref.get('row_sha256')
    if line is None:
        assert row_hash, ref
        matches = [(i + 1, row) for i, row in enumerate(values) if sha(canon(row)) == row_hash]
        assert len(matches) == 1, (path, row_hash, len(matches))
        line, row = matches[0]
    else:
        row = values[line - 1]
    if row_hash:
        assert sha(canon(row)) == row_hash, (path, line)
    return row, pointer(path, line, row)


def leaves(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from leaves(child)
    elif isinstance(value, list):
        for child in value:
            yield from leaves(child)
    elif isinstance(value, str):
        yield value


def extract_text(value, expected):
    matches = {text for text in leaves(value) if sha(text) == expected}
    assert len(matches) == 1, ('text SHA not uniquely present', expected, len(matches))
    return matches.pop()


def evidence(path_or_ref, identity, hashes, purpose, exact_source_version_aliases=()):
    """Match actual receipt bytes/row and parent/hash identity, never reinterpret verdict."""
    if isinstance(path_or_ref, dict):
        row, ref = row_reference(path_or_ref)
        strings = set(leaves(row))
        matched_identity = next((value for value in (identity, *exact_source_version_aliases) if value in strings), None)
        okay = matched_identity is not None and all(h in strings for h in hashes)
        if not okay:
            PENDING.append(dict(parent_document_id=identity, purpose=purpose,
                                reason='receipt lacks exact parent or selected text hashes', reference=ref,
                                missing=[h for h in [identity] + list(hashes) if h not in strings]))
        return dict(reference=ref, exact_parent_and_text_hashes_present=okay, purpose=purpose,
                    matched_receipt_document_identity=matched_identity,
                    exact_source_version_aliases_not_prefix_guesses=list(exact_source_version_aliases))
    file = read(path_or_ref)
    values = file['data'] if isinstance(file['data'], list) else [file['data']]
    matches = []
    for i, row in enumerate(values, 1):
        strings = set(leaves(row))
        if identity in strings and all(h in strings for h in hashes):
            matches.append(pointer(path_or_ref, i, row))
    if not matches:
        PENDING.append(dict(parent_document_id=identity, purpose=purpose,
                            reason='no exact parent+selected hashes row in referenced receipt', file=file['path'], hashes=list(hashes)))
    return dict(references=matches, exact_parent_and_text_hashes_present=bool(matches), purpose=purpose)


def grade(value):
    if isinstance(value, int):
        return value if 1 <= value <= 6 else None
    match = re.fullmatch(r'G?0?([1-6])', str(value))
    return int(match[1]) if match else None


def scope_kind(value):
    if not value:
        return 'unknown_not_content_reviewed_for_this_retention'
    if value.startswith('完整'):
        return 'declared_complete_scope_not_new_certification'
    if '片段' in value or '素材' in value:
        return 'declared_fragment_or_material'
    if '短写话' in value:
        return 'declared_short_writing_not_complete_composition_certified'
    return 'other_declared_scope'


def source_manifests():
    for _, source, _ in MAIN:
        manifest = read((BASE / source).parent / 'manifest.json')['data']
        for mapping in ('source_sha256', 'source_files', 'sources'):
            values = manifest.get(mapping)
            if isinstance(values, dict):
                for path, expected in values.items():
                    if isinstance(expected, str) and re.fullmatch('[0-9a-f]{64}', expected):
                        read(path, expected)
        if 'sha256' in manifest:
            read(BASE / source, manifest['sha256'])
        if 'qa_sha256' in manifest:
            read(BASE / source, manifest['qa_sha256'])
        if 'index_sha256' in manifest:
            read(BASE / source, manifest['index_sha256'])
    manifest = read(BASE / 'query-fit-reviewed337-v3/manifest.json')['data']
    for name, expected in manifest['artifacts'].items():
        read(BASE / 'query-fit-reviewed337-v3' / name, expected)


def base_body(row):
    source, ref = row_reference(row['body_source'])
    raw = extract_text(source, row['body_raw_sha256'])
    possible = {text for text in leaves(source) if sha(text) == row['body_sha256']}
    if not possible:
        # Historical base429 plain20 adapter explicitly removed ALL whitespace.
        # Recover only the representation whose exact frozen SHA matches; do
        # not silently apply that adapter to other current raw prose.
        possible = {text for text in (raw, ''.join(raw.split()), ''.join(line.strip() for line in raw.splitlines() if line.strip())) if sha(text) == row['body_sha256']}
        ref['selected_text_is_explicit_historical_derivative'] = True
        ref['selected_derived_body_sha256'] = row['body_sha256']
    assert len(possible) == 1, row['original_work_id']
    target = possible.pop()
    assert grade(source.get('grade', source.get('source_metadata', {}).get('grade'))) in (None, grade(row['grade']))
    prior, _ = row_reference(row['body_review'])
    strings = set(leaves(prior))
    approved = row['body_sha256'] if row['body_sha256'] in strings else row['body_raw_sha256']
    alias = row['document_id']
    assert alias in set(leaves(source)), (row['original_work_id'], alias)
    review = evidence(row['body_review'], row['original_work_id'], [approved], 'base429 prior body approval', (alias,))
    review['approved_representation_sha256'] = approved
    review['raw_to_existing_derived_representation_not_a_new_semantic_review'] = True
    return raw, target, ref, review


def new_parent(identity, group, row, raw, target, ref, **extra):
    return dict(parent_document_id=identity, group=group, selected_raw_body=raw,
                selected_raw_body_sha256=sha(raw), selected_body_for_existing_messages=target,
                selected_message_body_sha256=sha(target) if target is not None else None,
                raw_characters=len(raw), message_body_characters=len(target) if target is not None else None,
                grade=grade(row.get('grade', row.get('source_grade'))),
                source_grade_value_unchanged=row.get('grade', row.get('source_grade')),
                grade_basis=row.get('grade_basis', 'source reading/writing grade; not actor age'),
                genre=row.get('genre'), title=row.get('title', row.get('selected_title')),
                artifact_scope=row.get('artifact_scope', row.get('artifact_scope_original_declared')),
                split=row.get('split', 'pending_not_assigned_by_source'), selected_source=ref,
                query_rows=[], current_scope_certificate_is_inherited_not_new_semantic_review=True,
                no_new_fulltext_review=True, new_parent_count=0, training_ready=False, deployment=False,
                no_blind_holdout_claim=True, historical_opened_status_preserved=True, **extra)


def main():
    assert not OUT.exists(), 'new output only'
    source_manifests()
    baseline_file = read(BASE / 'body-review-progress-snapshot-v3-final/reviewed-source-parent-ledger.jsonl')
    baseline = baseline_file['data']
    assert len(baseline) == 429
    baseline_by_id = {row['original_work_id']: row for row in baseline}
    legacy_file = read(BASE / MAIN[0][1], '1df5b8b0d5df40112b287ffe9723ae55a0a0e1a385b21f50265244aad27da6e2')
    qp_registry = read(BASE / 'query-fit-reviewed337-v3/parents.actual337.registry.jsonl')['data']
    registry_by_id = {row['parent_document_id']: row for row in qp_registry}
    assert len(registry_by_id) == 337 and set(registry_by_id) <= set(baseline_by_id)
    extra = [row for row in baseline if row['original_work_id'] not in registry_by_id]
    assert len(extra) == 92
    parents, rows, conflicts, previous = {}, [], [], []

    def add_pair(parent, source, line, row, messages, query_status, approvals, selected=True, why=None):
        assert [m['role'] for m in messages] == ['user', 'assistant']
        assert all(isinstance(m['content'], str) and m['content'] for m in messages)
        q, a = (m['content'] for m in messages)
        descriptor = dict(row_id=row.get('id') or row.get('query_id') or parent['parent_document_id'] + '-existing-q',
                          parent_document_id=parent['parent_document_id'], group=parent['group'],
                          source_group_requested=source[0], source=pointer(BASE / source[1], line, row),
                          messages=messages, query_sha256=sha(q), assistant_body_sha256=sha(a),
                          messages_canonical_sha256=sha(canon(messages)), query_status=query_status,
                          grade=parent['grade'], scope_kind=scope_kind(parent['artifact_scope']),
                          split=parent['split'], source_variant=row.get('variant'),
                          mechanical_receipt_bindings=approvals, selected_candidate=selected,
                          unselected_reason=why, no_new_query_authored=True,
                          final_frozen_student_tokenizer_pass=None, exposure_frozen=False,
                          training_ready=False, deployment=False, no_blind_holdout_claim=True)
        rows.append(descriptor)
        if selected:
            assert a == parent['selected_body_for_existing_messages']
            parent['query_rows'].append(dict(row_id=descriptor['row_id'], query=q, query_sha256=sha(q),
                                              source=descriptor['source'], approval_bindings=approvals,
                                              query_status=query_status))

    for i, row in enumerate(legacy_file['data'], 1):
        identity = row['original_work_id']
        historical, href = row_reference(row['historical_source_ledger'])
        assert identity == historical['document_id']
        assert row['messages'] == historical['original_row']['messages'], identity
        assert sha(canon(row['messages'])) == row['messages_canonical_sha256']
        raw = row['messages'][1]['content']
        assert sha(raw) == row['original_body_sha256'] == historical['original_body_sha256']
        _, review_index = row_reference(row['historical_review_index'])
        parent = new_parent(identity, 'legacy1939_original_format_only', row, raw, raw,
                            pointer(BASE / MAIN[0][1], i, row),
                            retention_policy=row['retention_policy'], selected_original_messages_unchanged=True,
                            original_source_lineage=href, historical_review_index=review_index,
                            content_semantic_approval_not_prerequisite_for_retention=True,
                            full_content_quality_certified=False,
                            source_original_body_wins_over_edited_versions=True,
                            inherited_historical_identity='old training selection; some opened source reviews; not blind',
                            license=row['license'], attribution=row['attribution'])
        parents[identity] = parent
        add_pair(parent, MAIN[0], i, row, row['messages'], 'original_user_question_retained_format_only_not_query_semantic_certificate', [])

    for i, row in enumerate(read(BASE / MAIN[1][1])['data'], 1):
        identity = row['original_work_id']
        reg = registry_by_id[identity]
        b = baseline_by_id[identity]
        messages = row['messages']
        assert sha(messages[0]['content']) == row['query_sha256']
        assert sha(messages[1]['content']) == row['body_sha256'] == reg['body_sha256']
        assert grade(row['grade']) == grade(reg['grade']) == grade(b['grade'])
        assert row['split'] == reg['split'] == b['split']
        variant = [v for v in reg['query_variants'] if v['variant'] == row['variant']]
        assert len(variant) == 1 and variant[0]['query_sha256'] == row['query_sha256'] and variant[0]['query'] == messages[0]['content']
        proof = evidence(row['approval_receipt'], identity, [row['query_sha256'], row['body_sha256']], 'current337 query/body approval')
        is_collision = identity in parents and parents[identity]['group'] == 'legacy1939_original_format_only'
        if is_collision:
            alternate = new_parent(identity, 'query337_unselected_legacy_adaptation', row,
                                   messages[1]['content'], messages[1]['content'], pointer(BASE / MAIN[1][1], i, row))
            add_pair(alternate, MAIN[1], i, row, messages, 'prior_reviewed_adaptation_not_attachable_to_original', [proof], False,
                     'same legacy parent; user explicitly selects original1939 messages')
            conflicts.append(dict(parent_document_id=identity, kind='same_parent_different_body_original_priority',
                                  selected_raw_body_sha256=parents[identity]['selected_raw_body_sha256'],
                                  unselected_body_sha256=row['body_sha256'], unselected_query_sha256=row['query_sha256'],
                                  unselected_source=pointer(BASE / MAIN[1][1], i, row),
                                  original_messages_fixed=True, new_parent_increment=0))
            continue
        if identity not in parents:
            if row['body_sha256'] != b['body_sha256']:
                assert identity == 'body-v7-plain-0177'
                raw = messages[1]['content']
                body_ref = pointer(BASE / MAIN[1][1], i, row)
                selected_version = 'query-fit v3 latest body324 correction, supersedes base429'
                body_proof = proof
            else:
                raw, target, body_ref, body_proof = base_body(b)
                assert target == messages[1]['content']
                selected_version = 'query-fit v3 pairing with exact base429 selected body'
            parent = new_parent(identity, 'reviewed_query333_of337', row, raw, messages[1]['content'], body_ref,
                                selected_version=selected_version,
                                prior_base_record=pointer(BASE / 'body-review-progress-snapshot-v3-final/reviewed-source-parent-ledger.jsonl', baseline.index(b) + 1, b),
                                source_body_approval=body_proof, prior_base_body_approval=b['body_review'], prior_origin=b['origin'])
            parents[identity] = parent
        add_pair(parents[identity], MAIN[1], i, row, messages, 'independently_reviewed_pair_inherited', [proof])

    for b in baseline:
        identity = b['original_work_id']
        previous.append(dict(parent_document_id=identity, prior_record=pointer(BASE / 'body-review-progress-snapshot-v3-final/reviewed-source-parent-ledger.jsonl', baseline.index(b) + 1, b),
                             prior_body_sha256=b['body_sha256'], prior_body_source=b['body_source'],
                             alternative_accepted_versions=b['alternative_accepted_versions'],
                             baseline_body_current=identity not in parents or parents[identity]['selected_message_body_sha256'] == b['body_sha256'],
                             origin=b['origin'], new_parent_count=0))

    for b in extra:
        identity = b['original_work_id']
        assert identity not in parents
        raw, target, body_ref, body_proof = base_body(b)
        query = b['final_query']
        assert query['status'] == 'independently_reviewed' and sha(query['text']) == query['sha256']
        qproof = evidence(query['review'], identity, [query['sha256'], b['body_sha256']], 'base429 additional92 final question/body approval')
        parent = new_parent(identity, 'base429_additional92_resolved', b, raw, target, body_ref,
                            prior_origin=b['origin'], exact_selected_source_body_sha256=b['body_sha256'],
                            source_body_approval=body_proof)
        parents[identity] = parent
        src = ('base429extra92', 'body-review-progress-snapshot-v3-final/reviewed-source-parent-ledger.jsonl', 429)
        add_pair(parent, src, baseline.index(b) + 1, b,
                 [dict(role='user', content=query['text']), dict(role='assistant', content=target)],
                 'base429 independently reviewed question and selected body; mechanically resolved', [body_proof, qproof])

    for source in MAIN[2:]:
        group, path, expected_count = source
        values = read(BASE / path)['data']
        assert len(values) == expected_count
        for i, row in enumerate(values, 1):
            identity = row['parent_document_id']
            assert identity not in parents, (group, identity)
            ref = pointer(BASE / path, i, row)
            if group == 'body183':
                raw = row['raw_body']
                assert sha(raw) == row['raw_body_sha256'] == row['approved_raw_body_sha256']
                assert sha(canon(row['source_job'])) == row['source_job_canonical_sha256']
                art, artref = row_reference(row['selected_artifact'])
                assert extract_text(art, sha(raw)) == raw
                body_proof = evidence(row['inherited_fulltext_approval'], identity, [sha(raw)], 'v8 exact raw-body prior fulltext approval')
                parents[identity] = new_parent(identity, group, row, raw, None, ref,
                                               selected_artifact=artref, inherited_body_approval=body_proof,
                                               source_job_canonical_sha256=row['source_job_canonical_sha256'],
                                               query_status='pending_no_natural_question_selected',
                                               raw_body_retained_without_silent_flattening=True)
                rows.append(dict(row_id=identity + '-body-only-pending-query', parent_document_id=identity,
                                 group=group, source=ref, raw_body_sha256=sha(raw), messages=None,
                                 selected_candidate=True, query_status='pending_no_natural_question',
                                 grade=parents[identity]['grade'], split=parents[identity]['split'],
                                 mechanical_receipt_bindings=[body_proof], training_ready=False, deployment=False))
                continue
            messages = row['messages']
            raw = row['body_raw']
            q, target = messages[0]['content'], messages[1]['content']
            assert sha(raw) == row['body_raw_sha256']
            assert sha(q) == row.get('question_sha256', row.get('query_sha256'))
            assert sha(target) == row.get('derived_single_paragraph_sha256', row.get('body_sha256'))
            assert q == row.get('question', row.get('query'))
            expected_derived = ''.join(line.strip() for line in raw.splitlines() if line.strip())
            if target != expected_derived:
                PENDING.append(dict(parent_document_id=identity, purpose='raw-to-existing-message adapter',
                                    reason='existing derived body is not join stripped nonempty raw lines', source=ref))
            approval = row.get('query_body_approval_receipt') or row.get('approval_receipt') or row.get('query_alignment_receipt')
            assert approval, identity
            proof = evidence(approval, identity, [sha(q), sha(raw), sha(target)], 'current reviewed question/raw/derived body')
            parent = new_parent(identity, group, row, raw, target, ref,
                                inherited_approval=proof, selected_version=row.get('selected_version', 'current reviewed final QA source'),
                                original_job_sha256=row.get('source_job_sha256'),
                                source_job_and_raw_provenance={k: row[k] for k in ('source_jobs_file', 'source_jobs_file_sha256', 'source_raw_file', 'source_raw_file_sha256', 'selected_artifact_file', 'selected_artifact_sha256', 'selected_artifact_line') if k in row})
            parents[identity] = parent
            add_pair(parent, source, i, row, messages, 'independently_reviewed_pair_inherited', [proof])

    assert len(conflicts) == 8 and len({r['parent_document_id'] for r in conflicts}) == 4
    selected = [r for r in rows if r['selected_candidate']]
    pairs = [r for r in selected if r.get('messages')]
    body_only = [r for r in selected if not r.get('messages')]
    for parent in parents.values():
        parent['scope_kind'] = scope_kind(parent['artifact_scope'])
        parent['grade_unknown_preserved'] = parent['grade'] is None
        parent['paragraph_LF_count_in_raw'] = parent['selected_raw_body'].count('\n')
        parent['query_variant_count'] = len(parent['query_rows'])
        parent['body_content_characters_excluding_whitespace'] = len(re.sub(r'\s', '', parent['selected_raw_body']))
        parent['independent_plot_work_count_not_proven'] = True
        parent['final_split_frozen'] = False
        parent['final_frozen_student_tokenizer_pass'] = None
        parent['exposure_frozen'] = False

    forbidden = read(BASE / 'plan/forbidden_entities.json')['data']
    format_issues = []
    for row in pairs:
        alltext = ''.join(m['content'] for m in row['messages'])
        problems = dict(task_markers=[t for t in TAGS if t in alltext],
                        carriage_returns=alltext.count('\r'), line_feeds=alltext.count('\n'),
                        replacement_characters=alltext.count('\ufffd'),
                        held640_names=[name for name in forbidden if name in alltext])
        if any(problems.values()):
            format_issues.append(dict(row_id=row['row_id'], parent_document_id=row['parent_document_id'], **problems))

    def grouped(items, key, kind):
        table = defaultdict(list)
        for item in items:
            table[key(item)].append(item)
        result = []
        for fingerprint, values in table.items():
            if len(values) < 2:
                continue
            ids = sorted({v['parent_document_id'] for v in values})
            result.append(dict(kind=kind, fingerprint=fingerprint, rows=len(values), unique_parents=len(ids),
                               parent_document_ids=ids, row_ids=[v.get('row_id') for v in values],
                               body_hashes=sorted({v.get('assistant_body_sha256', v.get('selected_raw_body_sha256')) for v in values}),
                               splits=sorted({v['split'] for v in values}),
                               same_question_multiple_valid_essays_is_not_automatically_factual_conflict=True,
                               semantic_plot_or_answer_conflict_review_performed=False))
        return result

    duplicate_messages = grouped(pairs, lambda r: r['messages_canonical_sha256'], 'exact_message_duplicate')
    shared_queries = grouped(pairs, lambda r: r['query_sha256'], 'same_query_mechanical_group')
    raw_groups = grouped(list(parents.values()), lambda r: r['selected_raw_body_sha256'], 'exact_raw_body_group')
    whitespace_groups = grouped(list(parents.values()), lambda r: sha(re.sub(r'\s', '', r['selected_raw_body'])), 'whitespace_equal_body_group')
    baseline_changes = [r for r in previous if not r['baseline_body_current']]
    assert len(baseline_changes) == 5
    summary = dict(finished_at=datetime.now().astimezone().isoformat(),
                   selected_unique_parent_count=len(parents), input_current_candidate_rows=len(rows),
                   selected_candidate_rows_including_body_only=len(selected),
                   selected_existing_question_message_rows=len(pairs), body_only_query_pending_parents=len(body_only),
                   query_variants_are_not_additional_parents=True,
                   original_legacy_messages_rows=sum(r['group'] == 'legacy1939_original_format_only' for r in pairs),
                   reviewed_synthetic_or_adapted_Q_rows=sum(r['group'] != 'legacy1939_original_format_only' for r in pairs),
                   unselected_legacy_adaptation_rows=len(conflicts), unselected_legacy_adaptation_parents=4,
                   base429_extra92_resolved=len(extra), base429_old_body_version_changes=baseline_changes,
                   selected_parent_group_counts=dict(Counter(r['group'] for r in parents.values())),
                   grade_counts=dict(Counter(str(r['grade']) if r['grade'] is not None else 'unknown_source_G0' for r in parents.values())),
                   scope_kind_counts=dict(Counter(r['scope_kind'] for r in parents.values())),
                   original_scope_counts=dict(Counter(r['artifact_scope'] or 'unknown' for r in parents.values())),
                   split_counts=dict(Counter(r['split'] for r in parents.values())),
                   higher_grade_declared_complete_scope_parents=sum(r['grade'] is not None and r['grade'] >= 4 and r['scope_kind'] == 'declared_complete_scope_not_new_certification' for r in parents.values()),
                   train_identity_declared_complete_scope_parents=sum(r['split'] == 'train' and r['scope_kind'] == 'declared_complete_scope_not_new_certification' for r in parents.values()),
                   train_identity_higher_grade_declared_complete_scope_parents=sum(r['split'] == 'train' and r['grade'] is not None and r['grade'] >= 4 and r['scope_kind'] == 'declared_complete_scope_not_new_certification' for r in parents.values()),
                   source_scope_and_grade_are_not_new_semantic_certificates=True,
                   unique_parent_raw_body_characters=sum(r['raw_characters'] for r in parents.values()),
                   unique_parent_body_content_characters_without_whitespace=sum(r['body_content_characters_excluding_whitespace'] for r in parents.values()),
                   declared_complete_scope_raw_body_characters=sum(r['raw_characters'] for r in parents.values() if r['scope_kind'] == 'declared_complete_scope_not_new_certification'),
                   unknown_scope_raw_body_characters=sum(r['raw_characters'] for r in parents.values() if r['scope_kind'].startswith('unknown')),
                   existing_Q_row_content_characters_with_repeat_body=sum(sum(len(m['content']) for m in r['messages']) for r in pairs),
                   existing_Q_row_assistant_characters_with_repeat_body=sum(len(r['messages'][1]['content']) for r in pairs),
                   existing_Q_rows_payload_character_length_at_most2048=sum(sum(len(m['content']) for m in r['messages']) <= 2048 for r in pairs),
                   payload_character_count_is_not_final_tokenizer_or_role_EOS_encoded_length=True,
                   existing_train_identity_Q_rows=sum(r['split'] == 'train' for r in pairs),
                   final_frozen_encoded_row_budget=None, formal_training_ready_rows=0,
                   no_exposure_recipe_chosen=True, semantic_independent_work_count=None,
                   exact_message_duplicate_groups=len(duplicate_messages),
                   exact_raw_body_same_hash_groups=len(raw_groups), whitespace_equal_body_groups=len(whitespace_groups),
                   shared_query_groups=len(shared_queries),
                   shared_query_multiple_body_groups=sum(len(g['body_hashes']) > 1 for g in shared_queries),
                   shared_query_mixed_historical_split_groups=sum(len(g['splits']) > 1 for g in shared_queries),
                   same_query_factual_conflict_count=None,
                   same_query_factual_conflict_status='Not re-reviewed; open writing prompts may have multiple valid essays. Mechanical groups emitted, not a claim of zero semantic conflicts.',
                   actual_message_format_issue_rows=len(format_issues), receipt_or_adapter_pending_count=len(PENDING),
                   not_included=['v11 second100 unfinished', 'v12 unfinished', '8119 outside original1939', 'old local proofreading edits of original1939'],
                   new_fulltext_reviews=0, new_queries_authored=0, deployment=False, training_ready=False)
    summary['per_group_budget'] = {
        group: dict(parents=len(values), raw_body_characters=sum(r['raw_characters'] for r in values),
                    existing_Q_rows=sum(len(r['query_rows']) for r in values),
                    grades=dict(Counter(str(r['grade']) if r['grade'] is not None else 'unknown' for r in values)),
                    scope_kinds=dict(Counter(r['scope_kind'] for r in values)),
                    split_counts=dict(Counter(r['split'] for r in values)))
        for group in sorted({r['group'] for r in parents.values()})
        for values in [[r for r in parents.values() if r['group'] == group]]}

    # Freeze all read inputs, then write new files only. No mutable source gets edited.
    for absolute, item in CACHE.items():
        assert sha(Path(absolute).read_bytes()) == item['sha256'], item['path']
    OUT.mkdir()
    outputs = {}
    for name, values in (
            ('parents.selected.actual.jsonl', list(parents.values())),
            ('rows.current-candidates.actual.jsonl', rows),
            ('same-parent-unselected-adaptations.actual8.jsonl', conflicts),
            ('base429.previous-version-inventory.actual429.jsonl', previous),
            ('mechanical-duplicate-message-groups.jsonl', duplicate_messages),
            ('mechanical-shared-query-groups.jsonl', shared_queries),
            ('mechanical-body-groups.jsonl', raw_groups + whitespace_groups),
            ('format-issues.jsonl', format_issues), ('mechanical-provenance-pending.jsonl', PENDING)):
        path = OUT / name
        with path.open('x', encoding='utf-8', newline='\n') as stream:
            for row in values:
                stream.write(canon(row) + '\n')
        outputs[name] = dict(rows=len(values), sha256=sha(path.read_bytes()))
    summary['outputs'] = outputs
    with (OUT / 'summary.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    inventory = [{key: value for key, value in item.items() if key != 'data'} for item in CACHE.values()]
    with (OUT / 'source-file-inventory.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(dict(files=inventory, script_sha256=sha(Path(__file__).read_bytes()),
                                     all_sources_rechecked_before_freeze=True,
                                     local_only=True, no_GPU_no_external_upload=True), ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: v for k, v in summary.items() if k not in ('base429_old_body_version_changes', 'original_scope_counts', 'outputs')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
