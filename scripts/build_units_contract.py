#!/usr/bin/env python3
"""Deterministic, offline-only integer unit-conversion contract and audit.

No model/runtime routing. Character counts exclude persona and formatting prefix.
Numeric base means the quantity in the larger unit, even for reverse questions.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import random
import re
import time
from collections import Counter
from pathlib import Path

# Frozen copy of build_units_prototype.py's unit definitions and 24 FACTS.
UNITS = {
    '千米': ('length', 1000000), '米': ('length', 1000), '分米': ('length', 100),
    '厘米': ('length', 10), '毫米': ('length', 1),
    '吨': ('mass', 1000000), '千克': ('mass', 1000), '克': ('mass', 1),
    '周': ('time', 604800), '天': ('time', 86400), '小时': ('time', 3600),
    '分钟': ('time', 60), '秒': ('time', 1),
    '元': ('currency', 100), '角': ('currency', 10), '分': ('currency', 1),
    '平方米': ('area', 10000), '平方分米': ('area', 100), '平方厘米': ('area', 1),
    '立方米': ('volume', 1000000), '立方分米': ('volume', 1000),
    '升': ('volume', 1000), '立方厘米': ('volume', 1), '毫升': ('volume', 1),
}
PAIRS = [
    ('千米', '米'), ('米', '分米'), ('分米', '厘米'), ('厘米', '毫米'),
    ('米', '厘米'), ('米', '毫米'), ('吨', '千克'), ('千克', '克'),
    ('周', '天'), ('天', '小时'), ('小时', '分钟'), ('分钟', '秒'), ('小时', '秒'),
    ('元', '角'), ('角', '分'), ('元', '分'), ('平方米', '平方分米'),
    ('平方分米', '平方厘米'), ('平方米', '平方厘米'), ('立方米', '立方分米'),
    ('立方分米', '立方厘米'), ('立方分米', '升'), ('立方厘米', '毫升'), ('升', '毫升'),
]
TEMPLATES = (
    '请把目标量换成{to}。', '目标量等于多少{to}？', '用{to}表示目标量。',
    '将目标量换算成{to}。', '目标量换成{to}后是多少？', '求目标量对应的{to}数。',
    '如果统一用{to}来计量，目标量是多少？', '请完成目标量到{to}的单位换算。',
)
INSTRUCTIONS = {'direct': '只给答案，格式为“答案：数字加单位。”',
                'trace': '写出计算过程，先写单位关系，再做一次乘法或除法，最后写“答案：数字加单位。”'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def make_row(pair, direction, base, mode, template, distractors, variant):
    big, small = pair
    ratio = UNITS[big][1] // UNITS[small][1]
    forward = direction == 'forward'
    source, target = (big, small) if forward else (small, big)
    value, answer = (base, base * ratio) if forward else (base * ratio, base)
    relation = f'1{big}={ratio}{small}'
    equation = f'{value}×{ratio}={answer}' if forward else f'{value}÷{ratio}={answer}'
    final = f'答案：{answer}{target}。'
    assistant = final if mode == 'direct' else f'推导：{relation}；{equation}；{final}'
    # Deterministic, explicitly irrelevant records. Measurement units are disjoint
    # from the target pair so an accidental aggregation cannot be interpreted as
    # a multi-part target quantity.
    other_units = [u for u in ('秒', '克', '米', '元') if UNITS[u][0] != UNITS[big][0]]
    records = [f'无关记录：{2 + (variant * 37 + k * 113) % 997}{other_units[k]}。'
               for k in range(distractors)]
    main = f'目标量：{value}{source}。' + TEMPLATES[template].format(to=target)
    cut = (variant // 3) % (distractors + 1)
    question = ''.join(records[:cut]) + main + ''.join(records[cut:]) + INSTRUCTIONS[mode]
    case_id = f'{big}-{small}:{direction}:{base}'
    identity = ratio == 1
    return {'task': 'units', 'category': ('identity_control' if identity else UNITS[big][0]),
            'answer': str(answer), 'format': mode, 'direction': direction,
            'family': UNITS[big][0], 'from_unit': source, 'to_unit': target,
            'base_value': base, 'base_digit_count': len(str(base)), 'case_id': case_id,
            'base_fact_id': f'{big}-{small}:{base}',
            'group': f'{case_id}:t{template}:d{distractors}:v{variant}',
            'question': question,
            'messages': [{'role': 'user', 'content': question},
                         {'role': 'assistant', 'content': assistant}],
            'answer_value': answer, 'output_unit': target, 'template': template,
            'distractors': distractors, 'identity_control': identity}


def verify_row(row):
    """Parse prompt and trace; independently recompute using dimension scales."""
    messages = row['messages']
    if len(messages) != 2 or [m['role'] for m in messages] != ['user', 'assistant']:
        raise ValueError('expected one user/assistant turn')
    q, a = (m['content'] for m in messages)
    if q != row['question'] or not q.endswith(INSTRUCTIONS[row['format']]):
        raise ValueError('question or explicit mode differs')
    match = re.search(r'目标量：(\d+)([^。]+)。', q)
    if not match or q.count('目标量：') != 1:
        raise ValueError('missing or ambiguous target')
    value, source = int(match[1]), match[2]
    target = row['to_unit']
    if source != row['from_unit'] or UNITS[source][0] != UNITS[target][0]:
        raise ValueError('source unit or dimension differs')
    numerator = value * UNITS[source][1]
    if numerator % UNITS[target][1]:
        raise ValueError('noninteger result')
    result = numerator // UNITS[target][1]
    pair = next((p for p in PAIRS if (source, target) in (p, p[::-1])), None)
    if pair is None:
        raise ValueError('unsupported pair')
    big, small = pair
    direction = 'forward' if (source, target) == pair else 'reverse'
    base = value if direction == 'forward' else result
    if not 2 <= base <= 999 or row['base_value'] != base or row['direction'] != direction:
        raise ValueError('base or direction differs')
    if row['family'] != UNITS[source][0] or row['output_unit'] != target:
        raise ValueError('metadata unit differs')
    identity = UNITS[big][1] == UNITS[small][1]
    if row['identity_control'] != identity or row['category'] != ('identity_control' if identity else UNITS[source][0]):
        raise ValueError('identity control category differs')
    if row['answer'] != str(result) or row['answer_value'] != result:
        raise ValueError('answer metadata differs')
    if row['case_id'] != f'{big}-{small}:{direction}:{base}':
        raise ValueError('semantic identity differs')
    if row['base_fact_id'] != f'{big}-{small}:{base}' or row['base_digit_count'] != len(str(base)):
        raise ValueError('undirected fact identity or digit width differs')
    records = re.findall(r'无关记录：(\d+)([^。]+)。', q)
    if len(records) != row['distractors'] or not 0 <= len(records) <= 2:
        raise ValueError('distractor count differs')
    if any(u not in UNITS or UNITS[u][0] == UNITS[source][0] for _, u in records):
        raise ValueError('distractor dimension differs')
    stripped = re.sub(r'无关记录：\d+[^。]+。', '', q)
    expected_q = f'目标量：{value}{source}。' + TEMPLATES[row['template']].format(to=target) + INSTRUCTIONS[row['format']]
    if stripped != expected_q:
        raise ValueError('question asks different target or template')
    final = f'答案：{result}{target}。'
    if row['format'] == 'direct':
        if a != final:
            raise ValueError('direct response differs')
        return
    trace = re.fullmatch(r'推导：1([^=；]+)=(\d+)([^；]+)；(\d+)([×÷])(\d+)=(\d+)；' + re.escape(final), a)
    if not trace or a.count('答案：') != 1:
        raise ValueError('trace syntax or final field differs')
    left, ratio, right, operand, op, divisor, out = trace.groups()
    ratio, operand, divisor, out = map(int, (ratio, operand, divisor, out))
    if (left, right) != (big, small) or UNITS[left][1] != ratio * UNITS[right][1]:
        raise ValueError('unit relation is false')
    if operand != value or divisor != ratio or out != result:
        raise ValueError('calculation operands differ')
    if op != ('×' if direction == 'forward' else '÷'):
        raise ValueError('calculation direction differs')
    if (operand * divisor if op == '×' else operand // divisor) != out:
        raise ValueError('calculation is false')


def representative_values(pool, count, rng):
    """Seeded full-range sampling, stratified by the source pool's digit widths."""
    buckets = {width: [n for n in pool if len(str(n)) == width] for width in (1, 2, 3)}
    quotas = {width: count * len(values) // len(pool) for width, values in buckets.items()}
    remaining = count - sum(quotas.values())
    priority = sorted(buckets, key=lambda w: (count * len(buckets[w]) % len(pool), w), reverse=True)
    for width in priority[:remaining]:
        quotas[width] += 1
    values = []
    for width in (1, 2, 3):
        bucket = buckets[width][:]
        rng.shuffle(bucket)
        values.extend(bucket[i % len(bucket)] for i in range(quotas[width]))
    rng.shuffle(values)
    return values


def build_splits(train_rows=288000, seed=42, eval_per_cell=3):
    if train_rows <= 0 or train_rows % 288:
        raise ValueError('train_rows must be a positive multiple of 288')
    if eval_per_cell <= 0 or eval_per_cell > 99 or eval_per_cell % 3:
        raise ValueError('eval_per_cell must be a positive multiple of 3, at most 99')
    rng = random.Random(seed)
    splits = {s: [] for s in ('train', 'train-sample', 'dev.numeric', 'dev.combo', 'dev.wording', 'sealed.numeric')}
    per_cell = train_rows // 96
    train_pool = [n for n in range(2, 1000) if n % 10 not in (7, 8)]
    # Reserve the same pair+base in BOTH directions, before selecting any train
    # values. This prevents training on the inverse of a combination-dev fact.
    combo_values = representative_values(train_pool, len(PAIRS) * eval_per_cell, rng)
    numeric_values = {
        name: representative_values([n for n in range(2, 1000) if n % 10 == residue],
                                    len(PAIRS) * 2 * eval_per_cell, rng)
        for name, residue in (('dev.numeric', 7), ('sealed.numeric', 8))}
    for pi, pair in enumerate(PAIRS):
        reserved = combo_values[pi * eval_per_cell:(pi + 1) * eval_per_cell]
        for di, direction in enumerate(('forward', 'reverse')):
            pool = [n for n in train_pool if n not in reserved]
            rng.shuffle(pool)
            selected = []
            seen = set()
            i = 0
            while len(selected) < per_cell:
                base = pool[i % len(pool)]
                template = (i % len(pool) + i // len(pool)) % 6
                count = i % 3
                rows = [make_row(pair, direction, base, fmt, template, count, i)
                        for fmt in ('direct', 'trace')]
                i += 1
                if rows[0]['question'] in seen:
                    continue
                seen.add(rows[0]['question'])
                selected.append((base, template, count, i - 1))
                splits['train'].extend(rows)
            for j in range(max(3, eval_per_cell)):
                base, template, count, variant = selected[j % len(selected)]
                for fmt in ('direct', 'trace'):
                    splits['train-sample'].append(make_row(pair, direction, base, fmt, template, count, variant))
            offset = (pi * 2 + di) * eval_per_cell
            numbers = {name: values[offset:offset + eval_per_cell] for name, values in numeric_values.items()}
            numbers['dev.combo'] = reserved
            for name, values in numbers.items():
                for j, base in enumerate(values[:eval_per_cell]):
                    count = (j + pi * 2 + di) % 3
                    for fmt in ('direct', 'trace'):
                        splits[name].append(make_row(pair, direction, base, fmt, (pi + j + di) % 6, count, 10000 + j))
            for j in range(eval_per_cell):
                base, _, count, variant = selected[j % len(selected)]
                for fmt in ('direct', 'trace'):
                    splits['dev.wording'].append(make_row(pair, direction, base, fmt, 6 + j % 2, count, variant))
    for rows in splits.values():
        for row in rows:
            verify_row(row)
        rng.shuffle(rows)
    return splits


def external_audit_path(name, root=None):
    path = (Path(root) if root else Path(__file__).parent) / name
    # A linked worktree need not contain the primary workspace's untracked
    # historical audit scripts. Resolve its primary repository explicitly.
    git_pointer = Path(__file__).resolve().parents[1] / '.git'
    if not path.exists() and root is None and git_pointer.is_file():
        pointer = git_pointer.read_text(encoding='utf-8').strip()
        if pointer.startswith('gitdir: '):
            git_dir = Path(pointer[8:])
            if not git_dir.is_absolute():
                git_dir = git_pointer.parent / git_dir
            candidate = git_dir.resolve().parents[2] / 'scripts' / name
            if candidate.exists():
                path = candidate
    if not path.exists():
        raise FileNotFoundError(f'required audit source: {path}; supply --audit-root')
    return path


def load_tv(root=None):
    # Read just the existing pure TV helper, without importing graph-task parsers.
    path = external_audit_path('audit_train_eval_alignment.py', root)
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'tv')
    namespace = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), namespace)
    return namespace['tv'], sha(path.read_bytes())


def alignment(splits, audit_root=None):
    tv, source_sha = load_tv(audit_root)
    features = {'pair': lambda r: tuple(sorted((r['from_unit'], r['to_unit']))),
                'direction': lambda r: r['direction'], 'format': lambda r: r['format'],
                'distractor_count': lambda r: r['distractors'],
                'base_digit_count': lambda r: r['base_digit_count'],
                'pair_direction_format_distractors': lambda r: (
                    tuple(sorted((r['from_unit'], r['to_unit']))), r['direction'], r['format'], r['distractors'])}
    train = splits['train']
    results = {}
    passed = True
    train_q = {r['question'] for r in train}
    train_c = {r['case_id'] for r in train}
    train_facts = {r['base_fact_id'] for r in train}
    eval_q = set()
    for name, rows in splits.items():
        if name in ('train', 'train-sample'):
            continue
        distances = {key: tv(Counter(fn(r) for r in train), Counter(fn(r) for r in rows))
                     for key, fn in features.items()}
        q = {r['question'] for r in rows}
        overlap = len(q & train_q)
        cross_eval = len(q & eval_q)
        eval_q |= q
        semantic_overlap = len({r['case_id'] for r in rows} & train_c)
        undirected_overlap = len({r['base_fact_id'] for r in rows} & train_facts)
        okay = not overlap and not cross_eval and len(q) == len(rows) and max(distances.values()) <= .05
        if name != 'dev.wording' and (semantic_overlap or undirected_overlap):
            okay = False
        passed &= okay
        results[name] = {'tv': distances, 'train_question_overlap': overlap,
                         'other_eval_question_overlap': cross_eval,
                         'train_basecase_overlap': semantic_overlap, 'passed': okay}
        results[name]['train_undirected_fact_overlap'] = undirected_overlap
    return {'passed': bool(passed), 'threshold': .05, 'comparisons': results,
            'tv_source_sha256': source_sha,
            'intentional_ood': {'dev.numeric': 'base values ending 7; opened numeric OOD',
                                'sealed.numeric': 'base values ending 8; sealed, never print rows or model outputs',
                                'dev.combo': 'reserved undirected unit-pair/base groups in train number domain; both inverse directions excluded; opened combination OOD',
                                'dev.wording': 'templates 6/7 only; opened wording OOD; same target facts as train intentionally'}}


def dataset_stats(rows):
    return {'rows': len(rows), 'unique_questions': len({r['question'] for r in rows}),
            'unique_semantic_basecases': len({r['case_id'] for r in rows}),
            'unique_undirected_base_facts': len({r['base_fact_id'] for r in rows}),
            'content_tokens': sum(len(m['content']) for r in rows for m in r['messages']),
            'max_user_chars': max(len(r['question']) for r in rows),
            'max_assistant_chars': max(len(r['messages'][1]['content']) for r in rows),
            'max_content_chars': max(sum(len(m['content']) for m in r['messages']) for r in rows),
            'base_min': min(r['base_value'] for r in rows), 'base_max': max(r['base_value'] for r in rows),
            'distributions': {field: dict(sorted(Counter(str(r[field]) for r in rows).items()))
                              for field in ('format', 'direction', 'family', 'distractors', 'template', 'category', 'base_digit_count')},
            'pair_distribution': dict(sorted(Counter('|'.join(sorted((r['from_unit'], r['to_unit']))) for r in rows).items()))}


def generate(out, train_rows=288000, seed=42, eval_per_cell=3, vocab=None, audit_root=None):
    out = Path(out)
    if out.exists():
        raise FileExistsError(f'refusing overwrite: {out}')
    started = time.monotonic()
    splits = build_splits(train_rows, seed, eval_per_cell)
    report = alignment(splits, audit_root)
    if not report['passed']:
        raise ValueError(f'alignment gate failed: {report}')
    chars = {c for rows in splits.values() for r in rows for m in r['messages'] for c in m['content']}
    vocab_report = {'status': 'not_checked', 'characters': len(chars)}
    if vocab:
        raw = Path(vocab).read_bytes()
        text = raw.decode('utf-8-sig')
        vocabulary = json.loads(text)['vocabulary'] if Path(vocab).suffix == '.json' else text
        missing = chars - set(vocabulary)
        vocab_report = {'status': 'passed' if not missing else 'failed', 'sha256': sha(raw),
                        'characters': len(chars), 'oov': ''.join(sorted(missing))}
        if missing:
            raise ValueError(f'vocabulary gate failed; OOV={vocab_report["oov"]!r}')
    out.mkdir(parents=True)
    hashes, stats = {}, {}
    for name, rows in splits.items():
        path = out / f'{name}.jsonl'
        digest = hashlib.sha256()
        with path.open('xb') as fh:
            for row in rows:
                raw = (json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
                digest.update(raw)
                fh.write(raw)
        hashes[path.name] = digest.hexdigest()
        stats[name] = dataset_stats(rows)
    shortcut_path = external_audit_path('audit_rule_shortcuts.py', audit_root)
    spec = importlib.util.spec_from_file_location('units_existing_shortcut_audit', shortcut_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    shortcuts = {}
    shortcut_passed = True
    for name in ('dev.numeric', 'dev.combo', 'dev.wording'):
        groups = module.audit(out / f'{name}.jsonl')
        shortcuts[name] = {key: {method: {'correct': hit, 'total': n, 'accuracy': hit / n if n else None}
                                for method, (hit, n) in methods.items()}
                           for key, methods in groups.items()}
        for key, methods in groups.items():
            if key.endswith('/identity_control'):
                continue
            if any(n and hit / n > .5 for hit, n in methods.values()):
                shortcut_passed = False
    manifest = {'schema': 'units-contract-v2', 'deployment': False, 'seed': seed,
                'identity_definitions': {'case_id': 'unit pair + direction + base value; modes share a case',
                                         'base_fact_id': 'undirected unit pair + base value; inverse conversion shares a fact'},
                'number_domain': {'base': [2, 999], 'train_excluded_mod10': [7, 8],
                                  'dev_numeric_mod10': 7, 'sealed_numeric_mod10': 8,
                                  'scope': 'base target values; unrelated measurement noise is not a heldout numeric target',
                                  'sampling': 'seeded full-range numeric panels stratified by source-pool digit width'},
                'pair_count': len(PAIRS), 'splits': stats, 'file_hashes': hashes,
                'generator_sha256': sha(Path(__file__).read_bytes()),
                'unit_table_sha256': sha(json.dumps([UNITS, PAIRS], ensure_ascii=False, sort_keys=True).encode()),
                'alignment': report, 'vocabulary': vocab_report,
                'shortcut_audit': {'passed': shortcut_passed, 'source_sha256': sha(shortcut_path.read_bytes()),
                                   'identity_control': 'factor=1; report separately, not evidence of nontrivial rule learning',
                                   'results': shortcuts},
                'validation': {'all_rows_recomputed': True, 'no_full_prompt_conflicts': True},
                'content_token_definition': 'sum of Unicode user and assistant characters; excludes persona, labels, EOS; unique questions only within each split',
                'sealed_policy': 'sealed.numeric is frozen, aggregate-only audit; do not inspect model outputs or select checkpoint with it'}
    (out / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if not shortcut_passed:
        raise ValueError('shortcut gate failed; see frozen manifest (do not overwrite)')
    print(f'generated train={train_rows} content_tokens={stats["train"]["content_tokens"]} elapsed={time.monotonic()-started:.2f}s', flush=True)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('data/units-contract-v2'))
    parser.add_argument('--train-rows', type=int, default=288000)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--eval-per-cell', type=int, default=3)
    parser.add_argument('--vocab', type=Path)
    parser.add_argument('--audit-root', type=Path)
    args = parser.parse_args()
    manifest = generate(args.out, args.train_rows, args.seed, args.eval_per_cell, args.vocab, args.audit_root)
    print(json.dumps({'file_hashes': manifest['file_hashes'], 'alignment_passed': manifest['alignment']['passed'],
                      'shortcut_passed': manifest['shortcut_audit']['passed'], 'vocabulary': manifest['vocabulary']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
