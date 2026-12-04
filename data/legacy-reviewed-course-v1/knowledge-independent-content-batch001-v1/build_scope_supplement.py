"""New current selection index after scope feedback; frozen first verdicts stay intact."""
import hashlib
import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def read(name):
    return [json.loads(line) for line in (HERE / name).read_text(encoding='utf-8').splitlines()]


def write(name, rows):
    with (HERE / name).open('x', encoding='utf-8', newline='\n') as stream:
        for row in rows:
            stream.write(canonical(row) + '\n')


def main():
    first = read('reviews.actual100.independent-content.jsonl')
    originals = read('originals.actual78.content-selectable-candidate.jsonl')
    corrections = read('answer-corrections.actual2.pending-independent-review.jsonl')
    original_map = {row['id']: (line, row) for line, row in enumerate(originals, 1)}
    corrected_map = {row['id']: (line, row) for line, row in enumerate(corrections, 1)}
    assert first[64]['source_question_id'] == 'csq-10965'
    assert first[66]['source_question_id'] == 'csq-10579'
    supplement = dict(sample_position=65, source_question_id='csq-10965',
                      source_binding=first[64]['source_binding'],
                      original_review_path='reviews.actual100.independent-content.jsonl',
                      original_review_file_sha256=sha((HERE / 'reviews.actual100.independent-content.jsonl').read_bytes()),
                      original_review_canonical_row_sha256=sha(canonical(first[64])),
                      prior_decision='propose_answer_correction', prior_proposed_answer='错误。',
                      current_decision='hold', current_issue_code='life_scope_ambiguous',
                      source_question_unchanged=first[64]['source_question'],
                      source_options_unchanged=first[64]['source_options'],
                      current_training_answer=None,
                      reason='原句没有所有、一切或必须。NASA说明存在厌氧生命，能反驳所有个体都必须有氧，不能唯一排除原题指地球总体适居条件的概述。此题缺少可限定量词的额外课程上下文，撤回强制改答建议，隔离原答及新答，不能编人类条件救题。',
                      evidence=first[64]['external_references'],
                      review_identity='Original answer editor revisited scope after parent independent critique; not presented as a second independent approval',
                      historical_initial_verdict_preserved=True, new_answer_author_non_self_approval=True,
                      student_training_started=False, training_ready=False, deployment=False)
    name = 'scope-adjudication-supplement-v2.jsonl'
    write(name, [supplement])
    current = []
    for line, receipt in enumerate(first, 1):
        item = dict(sample_position=receipt['sample_position'], source_question_id=receipt['source_question_id'],
                    source_binding=receipt['source_binding'], grade=receipt['grade'], source_subject=receipt['subject'],
                    source_split='train', initial_review_file='reviews.actual100.independent-content.jsonl',
                    initial_review_file_sha256=sha((HERE / 'reviews.actual100.independent-content.jsonl').read_bytes()),
                    initial_review_line=line, initial_review_canonical_row_sha256=sha(canonical(receipt)),
                    initial_decision=receipt['decision'], current_decision=receipt['decision'],
                    currently_selectable_original=receipt['decision'] == 'accept_original',
                    current_source_version=None, source_question_and_options_unchanged=True,
                    source_answer_visible=True, previously_opened_train=True, blind_holdout=False,
                    final_course_approval=False, training_ready=False, deployment=False)
        if item['source_question_id'] in original_map:
            number, row = original_map[item['source_question_id']]
            filename = 'originals.actual78.content-selectable-candidate.jsonl'
            item['current_source_version'] = dict(file=filename, file_sha256=sha((HERE / filename).read_bytes()),
                                                  line=number, canonical_row_sha256=sha(canonical(row)),
                                                  messages_sha256=sha(canonical(row['messages'])))
        elif item['sample_position'] == 65:
            item.update(current_decision='hold', current_issue_code='life_scope_ambiguous',
                        superseding_scope_review=dict(file=name, file_sha256=sha((HERE / name).read_bytes()), line=1,
                                                      canonical_row_sha256=sha(canonical(supplement))),
                        prior_answer_correction_selected=False)
        elif item['sample_position'] == 67:
            number, row = corrected_map[item['source_question_id']]
            filename = 'answer-corrections.actual2.pending-independent-review.jsonl'
            item.update(current_source_version=dict(file=filename, file_sha256=sha((HERE / filename).read_bytes()),
                                                      line=number, canonical_row_sha256=sha(canonical(row)),
                                                      messages_sha256=sha(canonical(row['messages']))),
                        parent_independent_answer_check_communicated=True,
                        parent_check_summary='Parent reports actually reading source question/options and original/new answers and independently opening the original USGS study; accepts 错误 for67.',
                        formal_non_author_receipt_binding=None, formal_non_author_receipt_binding_pending=True)
        else:
            item['current_issue_code'] = receipt['issue_code']
        current.append(item)
    assert len(current) == len({row['source_question_id'] for row in current}) == 100
    assert sum(row['current_decision'] == 'accept_original' for row in current) == 78
    assert sum(row['current_decision'] == 'hold' for row in current) == 21
    assert sum(row['current_decision'] == 'propose_answer_correction' for row in current) == 1
    write('current-source-selection.actual100.index-v2.jsonl', current)
    with (HERE / 'current-selection.summary-v2.json').open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(dict(finished_at=datetime.now().astimezone().isoformat(), original_content_selectable_candidates=78,
                       answer_only_correction_candidates=1, excluded_holds=21, total_source_parents=100,
                       parent_id_or_question_option_edits=0, initial100_receipts_and_initial2_edits_preserved=True,
                       new_answer67_parent_independent_check_communicated=True, answer67_formal_receipt_binding_pending=True,
                       question65_scope_hold_not_corrected_gold=True,
                       current_index_sha256=sha((HERE / 'current-source-selection.actual100.index-v2.jsonl').read_bytes()),
                       scope_supplement_sha256=sha((HERE / name).read_bytes()),
                       training_ready=False, deployment=False), stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print((HERE / 'current-selection.summary-v2.json').read_text(encoding='utf-8'))


if __name__ == '__main__':
    main()
