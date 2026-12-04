"""Freeze human-readable AI local copyedit decisions; no teacher/network/model calls.

Inputs are already-opened exact legacy originals, not teacher jobs. This emitter
checks lineage and edits mechanically; its success is not semantic approval.
"""
import difflib
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAGS = ('【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】')


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode('utf-8')).hexdigest()


def canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines()]


def operations(original, candidate):
    work = original
    shift = 0
    result = []
    for kind, i, j, a, b in difflib.SequenceMatcher(a=original, b=candidate, autojunk=False).get_opcodes():
        if kind == 'equal':
            continue
        before, after, offset = original[i:j], candidate[a:b], i + shift
        assert work[offset:offset + len(before)] == before
        before_sha = sha(work)
        work = work[:offset] + after + work[offset + len(before):]
        result.append(dict(kind=kind, original_start=i, original_end=j,
                           candidate_start=a, candidate_end=b, apply_current_offset=offset,
                           before=before, after=after, before_body_sha256=before_sha,
                           after_body_sha256=sha(work),
                           reason='Only the explicit local copyedit described in the per-parent receipt; no independent semantic approval.'))
        shift += len(after) - len(before)
    assert work == candidate
    return result


def freeze(input_path, spec_path, output_dir):
    input_path, spec_path, output_dir = (Path(p).resolve() for p in (input_path, spec_path, output_dir))
    source_rows = rows(input_path)
    spec = json.loads(spec_path.read_text(encoding='utf-8'))
    assert sha(input_path.read_bytes()) == spec['input_sha256']
    assert len(source_rows) == len(spec['items'])
    index_path = ROOT / source_rows[0]['index_source']
    assert sha(index_path.read_bytes()) == source_rows[0]['index_source_sha256']
    indexed = rows(index_path)
    ledger_path = ROOT / indexed[0]['old1939_ledger']
    assert sha(ledger_path.read_bytes()) == indexed[0]['old1939_ledger_sha256']
    ledger = rows(ledger_path)
    seen = set()
    reviews, candidates, isolated = [], [], []
    for source, item in zip(source_rows, spec['items']):
        identity = source['legacy_id']
        assert identity == item['legacy_id'] and identity not in seen
        seen.add(identity)
        idx = indexed[source['index_line_one_based'] - 1]
        assert idx == source['source_provenance']
        old = ledger[idx['old1939_ledger_line'] - 1]
        body = source['source_body']
        assert old['document_id'] == identity and body == old['original_body']
        assert sha(body) == source['source_body_sha256'] == idx['original_body_sha256'] == old['original_body_sha256']
        assert source['source_grade'] == idx['source_grade']
        evidence = []
        for quote in item['quotes']:
            assert quote and quote in body, (identity, quote)
            at = body.index(quote)
            evidence.append(dict(quote=quote, start=at, end=at + len(quote)))
        common = dict(legacy_id=identity, parent_document_id=identity,
                      batch_position=source['batch_position'], source_grade=source['source_grade'],
                      source_grade_unchanged=True, source_title_local_only=source['source_title_local_only'],
                      input_kind='local_exact_original_source_not_teacher_job',
                      input_file=str(input_path.relative_to(ROOT)), input_file_sha256=spec['input_sha256'],
                      input_row_canonical_sha256=sha(canon(source)),
                      original_body_sha256=sha(body), original_body=body,
                      source_index_file=source['index_source'], source_index_sha256=source['index_source_sha256'],
                      source_index_line_one_based=source['index_line_one_based'],
                      source_index_row_canonical_sha256=sha(canon(idx)),
                      source_ledger_file=idx['old1939_ledger'], source_ledger_sha256=idx['old1939_ledger_sha256'],
                      source_ledger_line_one_based=idx['old1939_ledger_line'],
                      source_ledger_row_canonical_sha256=idx['old1939_ledger_row_canonical_sha256'],
                      source_train_path_local_only=idx['source_path_local_only'],
                      source_train_file_sha256=idx['source_file_sha256'],
                      source_train_line_one_based=idx['source_line_one_based'],
                      source_train_row_canonical_sha256=idx['source_row_canonical_sha256'],
                      bnu_primary_local_only=idx['bnu_primary_local_only'], bnu_primary_sha256=idx['bnu_primary_sha256'],
                      bnu_matching_raw_sources_local_only=idx['bnu_matching_raw_sources'],
                      attribution=idx['attribution'], license=idx['license'],
                      license_basis='Frozen BNU teaching/research metadata and attribution, not a new legal approval.',
                      original_author_school_sourceURL_stay_in_local_primary=True,
                      original_source_fulltext_read_by='legacy_review AI; not human/expert/non-editor approval',
                      prior_exact_original_review_evidence_in_frozen_index=idx['exact_original_fulltext_AI_review_evidence'],
                      prior_deidentified_variant_only_evidence=idx['historic_deidentified_derivative_review_only'],
                      history_check_scope='Frozen finite ledger inventory only; not an exhaustive history or blind holdout claim.',
                      review_reason=item['reason'], literal_evidence=evidence,
                      fact_scope_notes=item.get('fact_scope_notes', []),
                      source_plot_family_note=item.get('plot_family_note', ''),
                      source_title_query_mismatch_review_required=item.get('title_mismatch', False),
                      privacy_pattern_candidates_not_identity_certification=idx['privacy_pattern_candidates_not_identity_certification'],
                      privacy_semantic_findings_local_only=item.get('privacy_findings', []),
                      privacy_independent_recheck_required=True,
                      original_future_query_not_authored_or_approved=True,
                      exact_original_read_completed=True, editor_is_not_independent_approver=True,
                      independent_review_pass=False, expert_fact_review_claimed=False,
                      global_split_review_pass=False, near_duplicate_plot_review_pass=False,
                      final_course_admission_pass=False, final_encoding_pass=False,
                      local_only=True, not_for_gpu_or_external_upload=True,
                      training_ready=False, deployment=False, new_parent_count=0,
                      reviewed_at=datetime.now().astimezone().isoformat())
        review = dict(common, decision=item['decision'])
        reviews.append(review)
        if 'new_body' not in item:
            assert item['decision'] == 'isolate_source_unresolved'
            isolated.append(review)
            continue
        assert item['decision'] == 'faithful_copyedit_candidate_not_independently_approved'
        new = item['new_body']
        assert new and not any(t in new for t in TAGS) and '\r' not in new
        ops = operations(body, new)
        candidates.append(dict(common, body_raw=new, body_raw_sha256=sha(new), operations=ops,
                               full_unified_diff=''.join(difflib.unified_diff(body.splitlines(keepends=True), new.splitlines(keepends=True), fromfile='exact-legacy-original', tofile='local-faithful-copyedit-candidate')),
                               original_characters=len(body), candidate_characters=len(new),
                               editorial_changes=item['changes'],
                               original_event_role_number_ending_preservation_note=item['preservation_note']))
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    for kind, values in (('reviews', reviews), ('candidates', candidates), ('isolated', isolated)):
        target = output_dir / (kind + '.actual.local-only.jsonl')
        with target.open('x', encoding='utf-8', newline='\n') as stream:
            for value in values:
                stream.write(canon(value) + '\n')
        files[kind] = dict(path=str(target.relative_to(ROOT)), rows=len(values), sha256=sha(target.read_bytes()))
    manifest = dict(input_file=str(input_path.relative_to(ROOT)), input_sha256=spec['input_sha256'],
                    source_spec_sha256=sha(spec_path.read_bytes()),
                    original_read_count=len(reviews), faithful_local_editor_candidates=len(candidates),
                    isolated_count=len(isolated), isolated_ids=[r['legacy_id'] for r in isolated],
                    source_grade_counts=dict(Counter(r['source_grade'] for r in reviews)),
                    all_exact_source_body_grade_checks_pass=True, all_operation_chains_replayed=True,
                    mechanical_verification_not_semantic_approval=True,
                    source_main_train_hash_inherited_from_frozen_verified_index=True,
                    files=files, new_parent_count=0, local_only=True, training_ready=False,
                    deployment=False, finished_at=datetime.now().astimezone().isoformat())
    with (output_dir / 'manifest.local-only.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == '__main__':
    import sys
    freeze(*sys.argv[1:])
