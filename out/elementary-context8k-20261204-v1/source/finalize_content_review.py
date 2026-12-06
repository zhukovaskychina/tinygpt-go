"""Record this run's root-assistant review, bound to immutable actual outputs.

This is a receipt of a bounded review, not a general semantic evaluator or an
independent human audit. Never reuse these index annotations for another run.
"""
import collections
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT.parent / 'elementary-training-prep-20261204-v1'
EXPECTED = {
    'candidate': '66efb554c5d02853541844205b82f83dde9b93d8c8425c47ec08262eaf92e3aa',
    'init': '0d7b492a9893046bab62086646e4b5e8d00d5a61d4488040226d98f9c27580a4',
}
CHAT_FAILURES = {
    'candidate': {1, 4, 5, 6, 8, 13, 15, 17, 26, 32, 35, 46, 48, 68, 72, 95},
    'init': {1, 6, 8, 15, 17, 19, 20, 27, 31, 44, 46, 48, 50, 51, 54, 58, 67, 68, 72, 80, 85, 91},
}
COT_PASSES = {
    'candidate': {10, 11, 16, 17, 19, 29, 32, 37, 46, 47, 51, 56, 59, 62, 66, 78, 87, 92, 95},
    'init': {4, 6, 12, 21, 27, 33, 37, 44, 51, 71, 91},
}
REASONING_EXTRA_PASSES = {'candidate': {30, 52, 62}, 'init': {22, 87}}
REASONING_REJECT_CORRECT_LABEL = {'candidate': {19, 57}, 'init': {52}}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]

def main():
    out = ROOT / 'content-review-v1'
    out.mkdir(exist_ok=True)
    assert not (out / 'report.json').exists() and not (out / 'receipts.jsonl').exists()
    matrix = {}
    receipts = []
    for kind, raw_relative, oracle_relative, tools_relative in (
        ('candidate', 'post-eval-v1/six/raw.jsonl', 'post-eval-v1/oracles/cases.jsonl', 'post-eval-v1/tools/episodes.raw.jsonl'),
        ('init', 'baseline-init-six/raw.jsonl', 'baseline-init-oracles/cases.jsonl', 'warm-controls/tools/episodes.raw.jsonl'),
    ):
        raw = ROOT / raw_relative
        assert sha(raw) == EXPECTED[kind], 'Annotations belong to different model outputs'
        rows = read(raw)
        oracles = {(r['capability'], r['index']): r for r in read(ROOT / oracle_relative)}
        assert collections.Counter(r['dataset'] for r in rows) == dict.fromkeys(('math', 'reasoning', 'chat', 'essay', 'tools', 'cot'), 100)
        passed = collections.Counter()
        for row in rows:
            cap, index = row['dataset'], row['index']
            original_row_sha = hashlib.sha256(json.dumps(row, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            if cap == 'tools':
                continue  # Carrier replay cannot establish actual tool ability.
            note = ''
            if cap == 'math':
                score = oracles[cap, index]['score']
                if score['content_correct'] is None:
                    resolutions = {
                        ('candidate', 73): '871*87=75777; generated 870-8710=0 is false and does not answer the price question',
                        ('candidate', 86): '733*81=59373; generated pair 636960 and 131390 is not that result',
                        ('init', 47): '900*43=38700; generated long digit string is not the requested price and reaches generation limit',
                        ('init', 60): '451*26=11726; generated pair 45800 and 10000 is not the requested result',
                        ('init', 73): '871*87=75777; generated 870-871800=1710 is false and does not answer the price question',
                    }
                    assert (kind, index) in resolutions, 'Unreviewed mathematical output'
                    ok = False
                    note = resolutions[kind, index]
                else:
                    ok = score.get('unit_complete_correct') is True
                    note = 'Independent question arithmetic, all explicit equations, source-required units and observed stop'
            elif cap == 'reasoning':
                score = oracles[cap, index]['score']
                ok = ((score['conclusion_correct'] and index not in REASONING_REJECT_CORRECT_LABEL[kind])
                      or index in REASONING_EXTRA_PASSES[kind])
                note = 'Independent world oracle; root review of noncanonical labels and every added explanation'
                if index in REASONING_REJECT_CORRECT_LABEL[kind]:
                    note = 'Correct final label does not rescue repeated filler or unsupported explicit explanation'
            elif cap == 'cot':
                ok = index in COT_PASSES[kind]
                note = ('All explicit premises and conclusion supported by actual question; equivalent short proof accepted'
                        if ok else 'Wrong conclusion, misstated entity/place/premise, unsupported inference, or missing requested process')
            elif cap == 'chat':
                ok = index not in CHAT_FAILURES[kind]
                note = ('Actual request, role, persona, all generated dialogue turns and stopping reviewed; minor disfluency allowed'
                        if ok else 'Actual reply fails request/correctness/role/completeness or contains repeated filler')
                if kind == 'candidate' and index in (5, 32):
                    note = 'Strict no_repetition: repeated refusal clause or repeated grade predicate; relaxed semantic-only reading would add this row'
            else:
                ok = False
                text = row['predictions'][0]
                best = max(((text.count(text[i:i + 10]), text[i:i + 10]) for i in range(max(1, len(text) - 9))), default=(0, ''))
                note = 'Root inspected distinct output failure evidence: repetitive/garbled filler or incomplete off-topic response; no length proxy used'
                row = dict(row, repeat_evidence={'fragment': best[1], 'nonoverlapping_occurrences': best[0]})
            observed_stop = all(g['stop'] in ('eos', 'newline') for g in row['generation_raw'])
            gate = bool(ok and observed_stop)
            passed[cap] += gate
            receipts.append({'model': kind, 'capability': cap, 'index': index,
                             'raw_file_sha256': EXPECTED[kind], 'raw_row_sha256': original_row_sha,
                             'question': row['messages'][0]['content'], 'actual_predictions': row['predictions'],
                             'content_pass': bool(ok), 'strict_stop': observed_stop, 'gate_pass': gate,
                             'review_note': note, 'repeat_evidence': row.get('repeat_evidence')})
        tools_path = ROOT / tools_relative
        episodes = read(tools_path)
        assert len(episodes) == 100 and all(not e['calls'] for e in episodes)
        # Inspect actual no-call/clarification cases too: no successful final dialogue.
        for episode in episodes:
            receipts.append({'model': kind, 'capability': 'tools', 'id': episode['id'],
                             'raw_file_sha256': sha(tools_path), 'actual_predictions': [a['generation']['text'] for a in episode['actions']],
                             'gate_pass': False, 'review_note': 'No tool was executed; malformed first call or unsuccessful no-call/clarification response',
                             'violations': episode['violations'], 'metrics': episode['metrics']})
        passed['tools'] = 0
        matrix[kind] = {cap: int(passed[cap]) for cap in ('math', 'reasoning', 'chat', 'essay', 'tools', 'cot')}
    report = {
        'reviewer': 'root assistant; question-derived arithmetic/world oracle plus bounded actual-output content review; not independent expert certification',
        'rubric_path': str(OLD / 'evaluation/retention/content-rubric.json'),
        'rubric_sha256': sha(OLD / 'evaluation/retention/content-rubric.json'),
        'raw_sha256': EXPECTED, 'rows_per_capability': 100, 'matrix': matrix,
        'project_cold_baseline': {'math': 0, 'reasoning': 36, 'chat': 45, 'essay': 0, 'tools': 0, 'cot': 7},
        'chat_sensitivity': {'candidate_strict': matrix['candidate']['chat'], 'candidate_if_two_repetitions_accepted': matrix['candidate']['chat'] + 2},
        'regressions_against_warm_init': [cap for cap in matrix['candidate'] if matrix['candidate'][cap] < matrix['init'][cap] - 5],
        'acceptance': 'not accepted: absolute elementary competence and long-context use not established',
        'deployment': False,
        'nonclaims': ['Opened historical cases are not blind tests', 'Legacy chat is heavily persona/refusal focused',
                      'No invalid teacher receipt used as a student zero', 'Tool carrier replay, length scores and label-only CoT scores are not semantic gates',
                      'Absence of >5-point regression does not establish deliverable quality'],
    }
    (out / 'receipts.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in receipts), encoding='utf-8')
    report['receipts_sha256'] = sha(out / 'receipts.jsonl')
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
