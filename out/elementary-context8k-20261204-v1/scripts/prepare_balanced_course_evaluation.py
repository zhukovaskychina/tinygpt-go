"""Freeze natural-format legacy retention cases and content rubrics before training.

The legacy chat set contains arithmetic/persona questions and is retained as a
bridge, not described as a complete natural-dialogue examination. Essay gold
texts are NOT quality targets; the rubric judges the request and generated text.
"""
import argparse
import hashlib
import json
from pathlib import Path

from prompt_contract import normalize_training_messages, assert_no_task_markers


CAPS = ('math', 'reasoning', 'chat', 'essay', 'tools', 'cot')
RUBRICS = {
    'chat': {
        'criteria': ['answers_the_actual_request', 'content_correct', 'history_consistent',
                     'user_assistant_roles_correct', 'no_unjustified_refusal', 'complete', 'no_repetition'],
        'guidance': '允许正确同义表达。不能因措辞不同扣内容分。数学问题按正确结果判，不把自报人设当通用聊天成功。后续回答须依赖实际模型历史，不注入金标。',
    },
    'essay': {
        'criteria': ['on_topic', 'age_appropriate', 'events_and_references_coherent',
                     'factual_and_numerical_logic_correct', 'no_repetitive_filler',
                     'complete_ending', 'language_understandable'],
        'guidance': '按题意和实际全文判断。长度、标点、词汇数量不能代替质量。想象文允许明确拟人/虚构设定，但情节须自洽。不得照抄或模仿错误的旧金标。',
    },
    'cot': {
        'criteria': ['answers_the_actual_request', 'every_explicit_step_correct',
                     'evidence_supports_conclusion', 'no_invented_facts', 'complete', 'no_repetition'],
        'guidance': '结论正确而中间显式计算/引用错误仍不通过；允许等价且正确的简短推导。',
    },
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    inputs = {}
    for cap in CAPS:
        source = args.source/(cap+'.generalization.jsonl')
        rows = [json.loads(x) for x in source.read_text(encoding='utf-8-sig').splitlines() if x.strip()][:100]
        if len(rows) != 100:
            raise ValueError(f'{cap}: requires 100 legacy retention cases')
        selected = [dict(r, messages=normalize_training_messages(r['messages'])) for r in rows]
        for row in selected:
            assert_no_task_markers(row['messages'])
        target = args.out/source.name
        target.write_text(''.join(json.dumps(r, ensure_ascii=False, sort_keys=True)+'\n' for r in selected), encoding='utf-8')
        inputs[cap] = {'source': str(source.resolve()), 'source_sha256': sha(source), 'selected_sha256': sha(target),
                       'rows': 100, 'selection': 'original first 100, identical to historical evaluator',
                       'scope': 'opened historical retention set; not blind'}
    rubric = {'version': 'balanced-content-rubric-v1', 'rubrics': RUBRICS,
              'strict_stop': 'observed eos or newline before the configured generation/context limit',
              'retention': 'same cases and rubric for init and candidate; >5 percentage-point content decrease rejects',
              'essay_gate': 'percentage passing every content criterion AND strict_stop',
              'chat_gate': 'percentage passing every content criterion AND strict_stop',
              'exact_scores': 'retain for comparison only; never substitute for semantic chat/essay judgement',
              'teacher_limits': 'fixed offline teacher review plus independent full-text stratified audit; not expert certification',
              'nonclaims': ['legacy chat does not cover all natural dialogue', 'legacy tool carrier is not the new dynamic-schema protocol',
                            'no global unseen claim for opened historical sets']}
    rp = args.out/'content-rubric.json'
    rp.write_text(json.dumps(rubric, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    manifest = {'schema': 'balanced-eval-freeze-v1', 'cases': inputs, 'rubric_sha256': sha(rp),
                'preparer_sha256': sha(__file__), 'normalizer_sha256': sha(Path(__file__).with_name('prompt_contract.py')),
                'student_training_performed': False, 'deployment': False, 'actual_model_message_task_marker_count': 0}
    (args.out/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == '__main__':
    main()
