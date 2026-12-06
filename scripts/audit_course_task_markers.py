"""Fresh marker/input audit of explicitly supplied current JSONL files.

Report originals separately from normalized tokenizer text. Metadata is excluded.
Question conflicts are candidates for semantic review, never automatic bad-gold
labels: open writing/dialogue can have multiple valid answers.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from prompt_contract import TASK_LABELS, normalize_training_messages, assert_no_task_markers


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data', type=Path, action='append', required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    questions = defaultdict(dict)
    dialogues = {}
    reports = []
    with (args.out/'duplicates.jsonl').open('x', encoding='utf-8') as duplicate_file:
        for path in args.data:
            counts = Counter({x:0 for x in TASK_LABELS})
            normalized_counts = Counter({x:0 for x in TASK_LABELS})
            roles = defaultdict(Counter)
            rows = chars = changed = 0
            h = hashlib.sha256()
            with path.open('rb') as stream:
                for number, raw_line in enumerate(stream, 1):
                    h.update(raw_line)
                    if not raw_line.strip():
                        continue
                    row = json.loads(raw_line.decode('utf-8-sig'))
                    messages = row['messages']
                    normalized = normalize_training_messages(messages)
                    assert_no_task_markers(normalized)
                    rows += 1
                    changed += messages != normalized
                    for before, after in zip(messages, normalized):
                        chars += len(after['content'])
                        for marker in TASK_LABELS:
                            c = before['content'].count(marker)
                            counts[marker] += c
                            roles[before['role']][marker] += c
                            normalized_counts[marker] += after['content'].count(marker)
                    key = digest(normalized)
                    origin = {'path': str(path), 'line': number, 'id': row.get('id'), 'split': row.get('split')}
                    if key in dialogues:
                        duplicate_file.write(json.dumps({'first': dialogues[key], 'duplicate': origin, 'normalized_dialogue_sha256': key}, ensure_ascii=False)+'\n')
                    else:
                        dialogues[key] = origin
                    original_questions = [m['content'] for m in messages if m['role']=='user']
                    qkey = digest([m['content'] for m in normalized if m['role']=='user'])
                    akey = digest([m['content'] for m in normalized if m['role']=='assistant'])
                    questions[qkey].setdefault(akey, dict(origin, original_questions_sha256=digest(original_questions)))
            reports.append({'path': str(path), 'sha256': h.hexdigest(), 'rows': rows, 'normalized_message_characters': chars,
                            'changed_rows': changed, 'raw_model_text_markers': dict(counts),
                            'raw_markers_by_role': {k:dict(v) for k,v in roles.items()},
                            'normalized_model_text_markers': dict(normalized_counts)})
    conflicts = induced = 0
    with (args.out/'question-target-review.jsonl').open('x', encoding='utf-8') as target:
        for qkey, answers in questions.items():
            if len(answers) < 2:
                continue
            conflicts += 1
            normalization_induced = len({a['original_questions_sha256'] for a in answers.values()})>1
            induced += normalization_induced
            target.write(json.dumps({'normalized_question_sha256': qkey, 'normalization_induced_candidate': normalization_induced,
                                     'targets': answers, 'status': 'semantic review required; alternatives may be valid'}, ensure_ascii=False)+'\n')
    summary = {'files': reports, 'unique_normalized_dialogues': len(dialogues),
               'question_multiple_target_candidates': conflicts, 'normalization_induced_candidates': induced,
               'classification_metadata_was_not_tokenizer_input': True,
               'scope': 'Explicit input files only. Not a global source/semantic leakage proof.',
               'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (args.out/'report.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
