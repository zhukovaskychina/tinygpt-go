#!/usr/bin/env python3
"""Frozen unit-contract and six-capability evaluation; no training or solver at runtime."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import time

import prompt_contract
import score_retention_math

UNITS = {'千米', '米', '分米', '厘米', '毫米', '吨', '千克', '克', '周', '天', '小时',
         '分钟', '秒', '元', '角', '分', '平方米', '平方分米', '平方厘米',
         '立方米', '立方分米', '升', '立方厘米', '毫升'}
ALIASES = {'公里': '千米', '公斤': '千克', '公分': '厘米', '平米': '平方米'}
FINAL = re.compile(r'答案：(\d+)([^\d。；：\s]+)。$')
EQUATION = re.compile(r'(\d+)([×÷+\-])(\d+)=(\d+)')
CAPS = ('math', 'reasoning', 'chat', 'essay', 'tools', 'cot')


def now():
    return datetime.now().astimezone().isoformat()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def load(path):
    with Path(path).open(encoding='utf-8-sig') as f:
        return [json.loads(line) for line in f if line.strip()]


def norm(text):
    return re.sub(r'\s+', '', text.strip())


def canonical(text):
    for a, b in ALIASES.items():
        text = text.replace(a, b)
    return text


def final_quantity(text):
    text = canonical(text.strip())
    if text.count('答案：') != 1:
        return None
    match = FINAL.search(text)
    if not match or match[2] not in UNITS:
        return None
    return int(match[1]), match[2]


def answer_span(text):
    if text.count('答案：') != 1:
        return None
    m = FINAL.search(text)
    if not m:
        return None
    return m.start(1), m.end(2)


def score_unit(row, pred, stop):
    gold = row['messages'][-1]['content']
    value = row.get('answer_value', row.get('answer'))
    unit = row.get('output_unit', row.get('to_unit'))
    expected = (int(value), canonical(unit))
    exact = pred == gold
    arithmetic_false = False
    for a, op, b, result in EQUATION.findall(pred):
        a, b, result = int(a), int(b), int(result)
        correct = (a*b == result if op == '×' else b != 0 and a == b*result if op == '÷'
                   else a+b == result if op == '+' else a-b == result)
        arithmetic_false |= not correct
    return {'strict_exact': exact, 'final_correct': final_quantity(pred) == expected,
            'strict_with_stop': exact and stop in ('eos', 'newline'),
            'trace_exact': exact if row['format'] == 'trace' else None,
            'explicit_arithmetic_false': arithmetic_false, 'stop': stop}


def group_all(rows, correctness):
    grouped = defaultdict(list)
    for i, (row, correct) in enumerate(zip(rows, correctness)):
        grouped[row.get('group', row.get('case_id', str(i)))].append(correct)
    multiple = [v for v in grouped.values() if len(v) > 1]
    return {'groups': len(multiple), 'all_correct': sum(all(v) for v in multiple),
            'singleton_groups': sum(len(v) == 1 for v in grouped.values())}


def rows_with_task_label_policy(rows, task_labels='strip'):
    if task_labels not in ('strip', 'keep'):
        raise ValueError(f'unknown task label policy: {task_labels}')
    result = []
    for row in rows:
        messages = (prompt_contract.normalize_training_messages(row['messages']) if task_labels == 'strip'
                    else [dict(message) for message in row['messages']])
        if task_labels == 'strip':
            prompt_contract.assert_no_task_markers(messages)
        updated = dict(row, messages=messages)
        if 'question' in row:
            updated['question'] = messages[0]['content']
        result.append(updated)
    return result


def history_for_turn(messages, generated, turn, task_labels='strip'):
    if task_labels == 'strip':
        messages = prompt_contract.normalize_training_messages(messages)
        # Generated answers are evidence, not editable gold. Refuse to feed a
        # polluted history; callers record it and fail the remaining dialogue.
        prompt_contract.assert_no_task_markers([{'content': value} for value in generated[:turn]])
    elif task_labels != 'keep':
        raise ValueError(f'unknown task label policy: {task_labels}')
    text, n = '', 0
    for m in messages:
        if m['role'] == 'user':
            text += '问：' + m['content'] + '\n'
        else:
            if n == turn:
                return text + '答：'
            text += '答：' + generated[n] + '\n'
            n += 1
    raise ValueError('assistant turn absent')


def observed_stops(dialogue_stops):
    return {'stops': dict(Counter(stop for row in dialogue_stops for stop in row)),
            'length_cap_rows': sum('length_cap' in row for row in dialogue_stops)}


def generate_with_stops(torch, tg, model, enc, prompts, maximum, device, batch_size):
    """Same FP32 greedy math as tg.generate_batch, adding observed stop metadata."""
    results = []
    newline = enc.ids['\n']
    for start in range(0, len(prompts), batch_size):
        chunk = prompts[start:start+batch_size]
        b, t = len(chunk), max(map(len, chunk))
        limit = min(maximum, model.cfg['context'] - t)
        if limit < 1:
            raise ValueError(f'prompt of {t} tokens leaves no generation budget')
        ids = torch.full((b, t), tg.EOS, dtype=torch.long, device=device)
        pad = torch.zeros((b, t), dtype=torch.bool, device=device)
        seqs = [[] for _ in chunk]
        stops = [None] * b
        for j, p in enumerate(chunk):
            ids[j, t-len(p):] = torch.tensor(p, device=device)
            pad[j, t-len(p):] = True
        with torch.inference_mode():
            for _ in range(limit):
                positions = (pad.long().cumsum(dim=1)-1).clamp(min=0)
                nxt = model(ids, positions=positions, pad_mask=pad)[:, -1].argmax(-1).tolist()
                col = []
                for j, n in enumerate(nxt):
                    if stops[j] is not None:
                        col.append(tg.EOS)
                    elif n in (tg.EOS, newline):
                        stops[j] = 'eos' if n == tg.EOS else 'newline'
                        col.append(tg.EOS)
                    else:
                        seqs[j].append(n)
                        col.append(n)
                if all(s is not None for s in stops):
                    break
                ids = torch.cat((ids, torch.tensor(col, device=device)[:, None]), 1)
                pad = torch.cat((pad, torch.ones((b, 1), dtype=torch.bool, device=device)), 1)
        results.extend({'text': enc.decode(s), 'tokens': len(s), 'stop': stop or 'length_cap',
                        'effective_limit': limit} for s, stop in zip(seqs, stops))
    return results


def answer_ce(torch, model, enc, prefix, rows, device, batch_size, task_labels='strip'):
    import torch.nn.functional as F
    rows = rows_with_task_label_policy(rows, task_labels)
    values = []
    for start in range(0, len(rows), batch_size):
        chunk = rows[start:start+batch_size]
        sequences, spans = [], []
        for row in chunk:
            prompt = [0] + enc.encode(prefix + '问：' + row['messages'][0]['content'] + '\n答：')
            target = row['messages'][-1]['content']
            span = answer_span(target)
            if span is None:
                raise ValueError('missing unique gold final field')
            sequences.append(prompt + enc.encode(target + '\n') + [1])
            spans.append((len(prompt)+span[0]-1, len(prompt)+span[1]-1))
        size = max(map(len, sequences))
        ids = torch.full((len(chunk), size), 1, dtype=torch.long, device=device)
        for j, seq in enumerate(sequences):
            ids[j, :len(seq)] = torch.tensor(seq, device=device)
        with torch.inference_mode():
            logits = model(ids[:, :-1])
            for j, (a, b) in enumerate(spans):
                values.append(F.cross_entropy(logits[j, a:b].float(), ids[j, a+1:b+1]).item())
    return values


def evaluate_units(torch, tg, model, enc, prefix, path, device, batch_size, raw, task_labels='strip'):
    rows = rows_with_task_label_policy(load(path), task_labels)
    prompts = [[0] + enc.encode(prefix+'问：'+r['messages'][0]['content']+'\n答：') for r in rows]
    outputs = generate_with_stops(torch, tg, model, enc, prompts, 128, device, batch_size)
    ces = answer_ce(torch, model, enc, prefix, rows, device, batch_size, task_labels=task_labels)
    scores, buckets = [], defaultdict(list)
    for row, out, ce in zip(rows, outputs, ces):
        score = score_unit(row, out['text'], out['stop'])
        scores.append(score)
        for key in ('format', 'direction', 'family', 'distractors'):
            buckets[f'{key}={row.get(key)}'].append(score)
        raw.write(json.dumps({'dataset': Path(path).name, 'id': row.get('id'), 'task_labels': task_labels,
                             'question': row['messages'][0]['content'], 'gold': row['messages'][-1]['content'],
                             'answer_ce': ce, **out, **score}, ensure_ascii=False)+'\n')
    def summarize(items):
        return {'rows': len(items), **{k: sum(bool(v[k]) for v in items) for k in
                ('strict_exact', 'final_correct', 'strict_with_stop', 'explicit_arithmetic_false')},
                'stops': dict(Counter(v['stop'] for v in items))}
    result = summarize(scores)
    result.update(answer_ce=sum(ces)/len(ces), task_labels=task_labels,
                  grouped_final=group_all(rows, [s['final_correct'] for s in scores]),
                  by_group={k: summarize(v) for k, v in sorted(buckets.items())})
    return result


def score_math_observations(rows, generated_raw):
    """Offline question-derived oracle. Unsupported text remains review-pending."""
    scores = []
    for row, observed in zip(rows, generated_raw):
        messages = row['messages']
        if [m['role'] for m in messages] != ['user', 'assistant'] or len(observed) != 1:
            scores.append({'status': 'unscorable_review', 'reason': 'single-turn math panel required'})
            continue
        try:
            scores.append(score_retention_math.score_prediction(
                messages[0]['content'], observed[0]['text'], messages[1]['content'], observed[0]))
        except score_retention_math.UnsupportedQuestion as exc:
            scores.append({'status': 'unscorable_review', 'reason': str(exc)})
    unknown = sum(s.get('content_correct') is None for s in scores)
    stop_unknown = sum(s.get('strict_stop') is None for s in scores)
    passes = sum(s.get('unit_complete_correct') is True and s.get('strict_stop') is True for s in scores)
    result = {'rows': len(rows), 'scorable': len(rows)-unknown, 'unscorable_review': unknown,
              'known_content_correct': sum(s.get('content_correct') is True for s in scores),
              'missing_unit_rows': sum(s.get('missing_unit') is True and s.get('parsed_value') is not None for s in scores),
              'known_unit_complete_with_stop_correct': passes,
              'stop_evidence_pending_rows': stop_unknown,
              'gate_score': passes if not unknown and not stop_unknown else None,
              'gate_status': 'independent value, explicit equations, complete units and observed stop' if not unknown and not stop_unknown
                             else 'pending unsupported response/question or incomplete observed stop evidence',
              'metric_profile': 'opened-retention-math-unit-complete-stop-v1',
              'oracle_sha256': sha(score_retention_math.__file__), 'runtime_solver': False}
    return result, scores


def evaluate_six(torch, tg, model, enc, prefix, root, device, batch_size, raw, ref, task_labels='strip'):
    if task_labels == 'strip':
        prompt_contract.assert_no_task_markers([{'content': prefix}])
    summary = {}
    for cap in CAPS:
        rows = rows_with_task_label_policy(load(Path(root)/(cap+'.generalization.jsonl'))[:100], task_labels)
        if len(rows) != 100:
            raise ValueError(f'{cap}: expected 100 rows')
        outputs = [[] for _ in rows]
        generated_raw = [[] for _ in rows]
        stops = [[] for _ in rows]
        violations = [[] for _ in rows]
        budget = {'math': 96, 'reasoning': 96, 'chat': 512, 'essay': 1024, 'tools': 512, 'cot': 160}[cap]
        turns = max(sum(m['role'] == 'assistant' for m in r['messages']) for r in rows)
        for turn in range(turns):
            eligible = [i for i, r in enumerate(rows) if sum(m['role'] == 'assistant' for m in r['messages']) > turn]
            for i in eligible:
                if violations[i]:
                    outputs[i].append('')
                    stops[i].append('input_contract_violation')
                    generated_raw[i].append({'text': None, 'tokens': 0, 'stop': 'input_contract_violation',
                                              'not_generated': True, 'reason': 'raw earlier model output contains a task marker'})
            indices = [i for i in eligible if not violations[i]]
            if not indices:
                continue
            prompts = [[0]+enc.encode(prefix+history_for_turn(rows[i]['messages'], outputs[i], turn, task_labels=task_labels)) for i in indices]
            generated = generate_with_stops(torch, tg, model, enc, prompts, budget, device, batch_size)
            for i, out in zip(indices, generated):
                outputs[i].append(out['text'].strip())
                generated_raw[i].append(out)
                stops[i].append(out['stop'])
                found = [marker for marker in prompt_contract.TASK_LABELS if marker in out['text']]
                if task_labels == 'strip' and found:
                    violations[i].append({'turn': turn+1, 'kind': 'model_output_task_marker', 'markers': found})
        finals = [o[-1] for o in outputs]
        semantic_scores = [None] * len(rows)
        if cap == 'tools':
            result = ref.score_tools(rows, outputs, mode='rolling')
            result['legacy_diagnostic_score'] = result['full_correct']
            result['gate_score'] = None
            result['gate_status'] = 'pending actual tool execution and result-binding closed-loop evaluation'
        elif cap == 'math':
            result, semantic_scores = score_math_observations(rows, generated_raw)
            result['exact'] = sum(norm(p) == norm(r['messages'][-1]['content']) for p, r in zip(finals, rows))
            result['legacy_diagnostic_score'] = result['exact']
        elif cap == 'chat':
            result = ref.score_chat(rows, finals)
            result['legacy_diagnostic_score'] = result['exact']
            result['gate_score'] = None
            result['gate_status'] = 'pending frozen semantic rubric and independent review'
        elif cap == 'essay':
            result = ref.score_essay(rows, finals)
            result['legacy_diagnostic_score'] = result['rubric_mean']
            result['gate_score'] = None
            result['gate_status'] = 'length/punctuation proxy is diagnostic only; content review pending'
        else:
            result = {'rows': len(rows), 'exact': sum(norm(p) == norm(r['messages'][-1]['content']) for p, r in zip(finals, rows))}
            result['gate_score'] = result['exact']
            if cap in ('cot', 'reasoning'):
                result['legacy_diagnostic_score'] = result['exact']
                result['gate_score'] = None
                result['gate_status'] = ('pending independent source/premise, derivation and conclusion content review; '
                                         'conditional answer CE and explicit same-scene group gates also required'
                                         if cap == 'reasoning' else
                                         'pending premise, derivation and conclusion content review')
        result.update(observed_stops(stops))
        result['task_labels'] = task_labels
        result['contract_violation_rows'] = sum(bool(v) for v in violations)
        result['skipped_polluted_history_turns'] = sum(s == 'input_contract_violation' for row in stops for s in row)
        if cap == 'essay':
            result['truncated'] = result['length_cap_rows']
        summary[cap] = result
        for i, (row, pred, stop, observed) in enumerate(zip(rows, outputs, stops, generated_raw)):
            raw.write(json.dumps({'dataset': cap, 'index': i, 'messages': row['messages'], 'task_labels': task_labels,
                                  'predictions': pred, 'generation_raw': observed,
                                  'semantic_score': semantic_scores[i],
                                  'stops': stop, 'contract_violations': violations[i]}, ensure_ascii=False)+'\n')
        raw.flush()
        print('six', cap, json.dumps(result), flush=True)
    return summary


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--model', required=True)
    ap.add_argument('--tools', required=True)
    ap.add_argument('--reference-evaluator', required=True)
    ap.add_argument('--persona', required=True)
    ap.add_argument('--unit-data', action='append', default=[])
    ap.add_argument('--six-dir')
    ap.add_argument('--out', required=True)
    ap.add_argument('--device', default='cuda')
    ap.add_argument('--batch-size', type=int, default=32)
    ap.add_argument('--task-labels', choices=('strip', 'keep'), default='strip',
                    help='strip fixed leading task labels from every user turn (default); keep only for historical reproduction')
    return ap.parse_args(argv)


def main():
    args = parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch
    import torch_gpt as tg
    torch.set_num_threads(4)
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    del flat
    model.eval()
    enc = tg.Encoder(vocab)
    persona = json.loads(Path(args.persona).read_text(encoding='utf-8-sig'))
    prefix = '角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'.format(**persona)
    spec = importlib.util.spec_from_file_location('six_reference', args.reference_evaluator)
    ref = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    started = now()
    files = [args.model, args.persona, __file__, prompt_contract.__file__, score_retention_math.__file__, str(Path(args.tools)/'torch_gpt.py'), args.reference_evaluator, *args.unit_data]
    if args.six_dir:
        files.extend(str(Path(args.six_dir)/(c+'.generalization.jsonl')) for c in CAPS)
    summary = {'started_at': started, 'model_sha256': sha(args.model), 'inputs_sha256': {p: sha(p) for p in files},
               'config': cfg, 'dtype': 'FP32', 'decode': 'greedy', 'units_max_new': 128,
               'task_labels': args.task_labels,
               'six_format': f'{args.task_labels}-task-labels, rolling tools/chat', 'units': {}}
    (out/'inputs.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    start = time.monotonic()
    with (out/'raw.jsonl').open('x', encoding='utf-8') as raw:
        for path in args.unit_data:
            result = evaluate_units(torch, tg, model, enc, prefix, path, args.device, args.batch_size, raw, task_labels=args.task_labels)
            summary['units'][Path(path).name] = result
            raw.flush()
            print('units', Path(path).name, result['rows'], result['final_correct'], 'CE', result['answer_ce'], flush=True)
        if args.six_dir:
            summary['six'] = evaluate_six(torch, tg, model, enc, prefix, args.six_dir, args.device, args.batch_size, raw, ref, task_labels=args.task_labels)
    summary.update(finished_at=now(), elapsed_seconds=time.monotonic()-start)
    (out/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('finished_at='+summary['finished_at'], flush=True)


if __name__ == '__main__':
    main()
