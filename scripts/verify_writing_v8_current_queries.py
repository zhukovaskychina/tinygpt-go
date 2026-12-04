"""Mechanical readback only; deliberately cannot approve authored questions."""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def main(directory):
    directory = Path(directory).resolve()
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    inventory = json.loads((directory / 'source-file-inventory.json').read_text(encoding='utf-8'))
    for item in inventory:
        assert sha((ROOT / item['path']).read_bytes()) == item['sha256'], item['path']
    path = directory / 'questions.actual.candidate.jsonl'
    assert sha(path.read_bytes()) == manifest['artifacts'][path.name]['sha256']
    questions = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    source = ROOT / 'data/balanced-writing-v1/body-batch-v8/current-body-reviewed183-index-v1/parents.actual183.body-version-index.jsonl'
    assert sha(source.read_bytes()) == manifest['source_index_sha256']
    current = [json.loads(line) for line in source.read_text(encoding='utf-8').splitlines()]
    assert len({row['parent_document_id'] for row in questions}) == len(questions)
    forbidden = json.loads((ROOT / 'data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf-8'))
    for question in questions:
        original = current[question['position_in_current183'] - 1]
        assert question['parent_document_id'] == original['parent_document_id']
        assert question['body_raw'] == original['raw_body']
        assert sha(question['body_raw']) == question['body_raw_sha256'] == original['raw_body_sha256']
        assert question['source_current_index']['canonical_row_sha256'] == sha(canonical(original))
        assert question['current_raw_body_prior_approval'] == original['inherited_fulltext_approval']
        assert question['grade'] == original['grade'] and question['artifact_scope'] == original['artifact_scope']
        assert sha(question['question']) == question['question_sha256']
        for evidence in question['literal_body_support']:
            assert question['body_raw'][evidence['start']:evidence['end']] == evidence['quote']
        assert question['question_semantic_review_pass'] is False
        assert question['independent_query_body_review_required'] is True
        assert question['training_ready'] is question['deployment'] is False
        assert question['new_parent_count'] == question['new_body_edits'] == 0
        assert question['teacher_stop_evidence']['finish_reason'] == 'eos'
        assert question['historical_flattened_body'] == original['historical_flattened_body']
        assert question['historical_flattened_body_sha256'] == original['historical_flattened_body_sha256']
        assert question['prospective_newline_only_body_sha256'] == original['prospective_newline_only_body_sha256']
        assert not any(char in question['question'] for char in ('\r', '\n', '\ufffd'))
        assert '\r' not in question['body_raw']
        assert not any(tag in question['question'] + question['body_raw'] for tag in ('【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】'))
        assert not any(name in question['question'] + question['body_raw'] for name in forbidden)
    result = dict(finished_at=datetime.now().astimezone().isoformat(),
                  questions=len(questions), source_files_rehashed=len(inventory),
                  candidate_file_sha256=sha(path.read_bytes()), manifest_sha256=sha((directory / 'manifest.json').read_bytes()),
                  exact_current_body_grade_scope_source_and_quote_checks=True,
                  all_original_body_raw_unchanged=True, authored_question_approval_count=0,
                  teacher_EOS_source_retained_not_student_stop=True,
                  no_final_adapter_or_encoding_approval=True, new_parent_count=0,
                  training_ready=False, deployment=False)
    with (directory / 'independent-mechanical-readback.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1])
