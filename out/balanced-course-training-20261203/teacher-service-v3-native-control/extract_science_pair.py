"""Explicit final-segment derivative; never changes a teacher raw file."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts'))
from prepare_science_review_pilot import compare


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    here = Path(__file__).resolve().parent
    source = here / 'completed-science-pair'
    out = here / 'science-pair-final-analysis-v1'
    out.mkdir(exist_ok=False)
    jobs = here / 'inputs/science47-sampling-both.jobs.jsonl'
    expected_path = ROOT / 'data/science-review-pilot-v1/independent-review-v2/reviews.actual47.jsonl'
    expected = {r['job_id']: r for r in map(json.loads, expected_path.read_text(encoding='utf-8').splitlines())}
    summary = {'not_a_student_evaluation': True, 'opened_calibration_only': True,
               'original_raw_files_unchanged': True, 'code_sha256': sha(__file__),
               'expected_source_sha256': sha(expected_path), 'jobs_sha256': sha(jobs), 'conditions': {}}
    for enabled, name in [(False, '0001_science47_nonthinking_sampled'),
                          (True, '0002_science47_thinking_sampled')]:
        raw_path = source / (name + '.raw.jsonl')
        rows = list(map(json.loads, raw_path.read_text(encoding='utf-8').splitlines()))
        finals = []
        errors = []
        for row in rows:
            final = row['raw_text']
            thought = None
            try:
                if enabled:
                    ids = row['generated_token_ids']
                    assert row['finish_reason'] == 'eos', 'No observed EOS'
                    assert row['observed_stop_token_id'] == 151645 == ids[-1], 'Unexpected stop/token IDs'
                    assert len(ids) == row['completion_tokens'] + 1, 'Token count mismatch'
                    assert final.endswith('<|im_end|>'), 'Missing literal observed EOS'
                    final = final[:-len('<|im_end|>')]
                    assert final.count('<think>') == 1 and final.count('</think>') == 1, 'Ambiguous thought boundary'
                    before, final = final.split('</think>', 1)
                    assert before.lstrip().startswith('<think>'), 'Unexpected thought prefix'
                    thought = before.lstrip()[len('<think>'):]
                    final = final.strip()
                    assert '<think>' not in final and '</think>' not in final, 'Nested final tags'
                derived = dict(row, raw_text=final,
                               raw_text_is_explicit_derived_final=True,
                               original_raw_file_sha256=sha(raw_path),
                               original_receipt_sha256=hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False,
                                                                  separators=(',', ':')).encode()).hexdigest(),
                               extraction_policy='observed tags and observed EOS only; no content repair',
                               original_raw_text=row['raw_text'], thought_segment_audit_only=thought)
                finals.append(derived)
            except AssertionError as error:
                errors.append({'job_id': row['job_id'], 'error': str(error), 'original_receipt': row})
                # Preserve the invalid original; comparison must mark it unscorable.
                finals.append(dict(row, extraction_failed=str(error), raw_text_is_explicit_derived_final=False))
        derived_path = out / (name + '.derived-final-receipts.jsonl')
        derived_path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in finals), encoding='utf-8')
        report = compare(jobs, derived_path, out / (name + '.comparison'))
        compared = list(map(json.loads, (out / (name + '.comparison/comparison.receipts.jsonl')).read_text(encoding='utf-8').splitlines()))
        correct = wrong = unscorable = uncertain = excluded = 0
        matched = []
        for row in compared:
            gold = expected[row['job_id']]['independent_expected_option']
            answer = row.get('teacher_answer')
            status = 'excluded_ambiguous_question'
            if gold is None:
                excluded += 1
            elif not answer:
                unscorable += 1
                status = 'unscorable'
            elif answer['uncertain']:
                uncertain += 1
                status = 'uncertain'
            elif answer['selected_options'] == [gold]:
                correct += 1
                status = 'correct'
            else:
                wrong += 1
                status = 'wrong'
            matched.append({'job_id': row['job_id'], 'independent_expected': gold, 'status': status,
                            'question': row['question'], 'options': row['options'], 'teacher_answer': answer})
        summary['conditions'][str(enabled)] = dict(original_raw_sha256=sha(raw_path), derived_sha256=sha(derived_path),
                rows=len(rows), extraction_errors=errors, expected_available=34, correct=correct, wrong=wrong,
                uncertain=uncertain, unscorable=unscorable, excluded_ambiguous=excluded,
                source_gold_agreement_diagnostic_only=report['counts'], matched=matched)
    (out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: {n: v[n] for n in ['correct', 'wrong', 'uncertain', 'unscorable', 'excluded_ambiguous']}
                      for k, v in summary['conditions'].items()}, ensure_ascii=False))


if __name__ == '__main__':
    main()
