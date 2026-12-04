"""Read-only independent review; never import a producer for the main oracle."""
import collections
import copy
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data/rule-expansion-v1/inventory-v2'
OUT = Path(__file__).parent / 'rules-independent-review.json'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda: f.read(1048576), b''):
            h.update(part)
    return h.hexdigest()


def parse_expr(text):
    """Recursive descent over explicit rational literals, not Python eval/AST."""
    tokens = re.findall(r'\d+(?:\.\d+)?|[()+\-×÷/]', text)
    if ''.join(tokens) != text:
        raise ValueError('unexpected expression character')
    cursor = 0

    def atom():
        nonlocal cursor
        token = tokens[cursor]
        cursor += 1
        if token == '(':
            node = add()
            assert tokens[cursor] == ')'
            cursor += 1
            return node
        value = Fraction(token)
        if cursor < len(tokens) and tokens[cursor] == '/':
            cursor += 1
            value /= Fraction(tokens[cursor])
            cursor += 1
        return ('number', value)

    def multiply():
        nonlocal cursor
        node = atom()
        while cursor < len(tokens) and tokens[cursor] in ('×', '÷'):
            op = tokens[cursor]
            cursor += 1
            node = (op, node, atom())
        return node

    def add():
        nonlocal cursor
        node = multiply()
        while cursor < len(tokens) and tokens[cursor] in ('+', '-'):
            op = tokens[cursor]
            cursor += 1
            node = (op, node, multiply())
        return node

    result = add()
    assert cursor == len(tokens)
    return result


def value(node):
    if node[0] == 'number':
        return node[1]
    op, left, right = node
    a, b = value(left), value(right)
    if op == '+': return a + b
    if op == '-': return a - b
    if op == '×': return a * b
    if op == '÷': return a / b
    raise ValueError(op)


def canonical(node):
    if node[0] == 'number': return str(node[1])
    op, a, b = node[0], canonical(node[1]), canonical(node[2])
    if op in ('+', '×'): a, b = sorted((a, b))
    return '(' + a + {'×': '*', '÷': '/'}.get(op, op) + b + ')'


def math_from_text(row):
    prompt, answer = [m['content'] for m in row['messages']]
    text = re.sub(r'^题纸编号\d+，这个编号不参与计算。', '', prompt)
    result_text = answer.rsplit('答案：', 1)[-1]
    numbers = re.findall(r'\d+(?:\.\d+)?(?:/\d+)?', text)
    division_pair = None
    if '格式为商q，余数r' in text:
        a, b = map(int, numbers[:2])
        match = re.fullmatch(r'商(\d+)，余数(\d+)', result_text)
        assert match, 'bad remainder format'
        q, r = map(int, match.groups())
        assert b * q + r == a and 0 <= r < b, 'false division identity'
        fact = f'remainder:{a}:{b}'
        if r == 0: division_pair = (a, b)
        return fact, None, division_pair
    if '前者是大于' in text or '相比是什么关系' in text:
        a, b = map(Fraction, numbers[:2])
        expected = '大于' if a > b else '小于' if a < b else '等于'
        assert result_text == expected, 'false numeric comparison'
        return f'compare:{a}:{b}', None, None
    if any(word in text for word in ('又放入', '新添', '后来运来')):
        expression = numbers[0] + '+' + numbers[1]
    elif any(word in text for word in ('取走', '借出', '运走')):
        expression = numbers[0] + '-' + numbers[1]
    elif any(word in text for word in ('每盒装', '每排摆', '每袋放')):
        expression = numbers[0] + '×' + numbers[1]
    elif any(word in text for word in ('平均分给', '平均放在', '平均装入')):
        expression = numbers[0] + '÷' + numbers[1]
    else:
        candidates = re.findall(r'[0-9(][0-9.+/×÷()\-]*', text)
        assert len(candidates) == 1, 'ambiguous arithmetic extraction'
        expression = candidates[0]
    node = parse_expr(expression)
    expected = value(node)
    assert Fraction(result_text) == expected, 'false arithmetic final answer'
    if node[0] == '÷' and node[1][0] == node[2][0] == 'number':
        division_pair = (int(node[1][1]), int(node[2][1]))
    if '请列出每一步' in text:
        equations = answer.split('；')[:-1]
        expected_nodes = [node]
        if node[1][0] != 'number':
            expected_nodes = [node[1], (node[0], ('number', value(node[1])), node[2])]
        assert len(equations) == len(expected_nodes), 'incorrect trace length'
        for equation, expected_node in zip(equations, expected_nodes):
            left, right = equation.split('=')
            assert value(parse_expr(left)) == Fraction(right), 'false trace equality'
            assert canonical(parse_expr(left)) == canonical(expected_node), 'unrelated trace step'
        assert Fraction(equations[-1].split('=')[1]) == expected
    else:
        assert answer == result_text, 'extra direct answer text'
    return canonical(node), node, division_pair


def graph_from_text(row):
    question = row['messages'][0]['content']
    facts_text, query_text = re.split(r'。(?:问题|请问|判断)：', question)
    facts_text = facts_text.split('：', 1)[1]
    edges, inverse = [], 0
    for clause in facts_text.split('；'):
        match = re.fullmatch(r'(.+)比(.+)([大小])', clause)
        a, b, direction = match.groups()
        edges.append((a, b) if direction == '大' else (b, a))
        inverse += direction == '小'
    match = re.match(r'(.+)比(.+)大吗？', query_text)
    a, b = match.groups()
    nodes = sorted(set(x for edge in edges for x in edge) | {a, b})
    indices = {x: i for i, x in enumerate(nodes)}
    reach = [0] * len(nodes)
    for x, y in edges: reach[indices[x]] |= 1 << indices[y]
    for k in range(len(nodes)):
        for i in range(len(nodes)):
            if reach[i] & (1 << k): reach[i] |= reach[k]
    assert not any(reach[i] & (1 << i) for i in range(len(nodes))), 'cycle'
    yes = bool(reach[indices[a]] & (1 << indices[b]))
    no = bool(reach[indices[b]] & (1 << indices[a]))
    expected = '是' if yes else '否' if no else '无法确定'
    answer = row['messages'][1]['content']
    assert answer.rsplit('答案：', 1)[-1] == expected, 'false closure answer'
    if '请给出一条依据' in question:
        if expected == '无法确定':
            assert answer == '证据不足；答案：无法确定'
        else:
            chain = answer.split('；')[0].removeprefix('依据：').split('>')
            start, end = (a, b) if yes else (b, a)
            assert chain[0] == start and chain[-1] == end
            assert all(edge in edges for edge in zip(chain, chain[1:])), 'non-factual proof edge'
    else:
        assert answer == expected
    fact_nodes = {x for edge in edges for x in edge}
    predictions = {}
    for name, edge in [('first_fact_only', edges[0]), ('last_fact_only', edges[-1])]:
        predictions[name] = '是' if edge == (a, b) else '否' if edge == (b, a) else '无法确定'
    predictions['missing_query_else_yes'] = '无法确定' if a not in fact_nodes or b not in fact_nodes else '是'
    for label in ('是', '否', '无法确定'): predictions['constant_' + label] = label
    assert row['metadata']['fact_count'] == len(edges)
    assert row['metadata']['inverse_count'] == inverse
    return {'edges': edges, 'query': [a, b], 'label': expected, 'nodes': nodes,
            'predictions': predictions, 'facts': len(edges)}


def main():
    report = {'target': str(DATA), 'model_executed': False, 'sealed_policy':
        'No sealed question/answer rendered for human inspection. Machine-only opaque canonical/hash isolation summaries.',
        'files': {}, 'independent_math': {}, 'independent_logic': {}, 'findings': []}
    manifest = json.loads((DATA / 'manifest.json').read_text(encoding='utf-8'))
    for name, record in manifest['files'].items():
        actual = digest(DATA / name)
        assert actual == record['sha256']
        report['files'][name] = {'sha256': actual, 'rows_declared': record['rows']}
    all_facts, broader_division, samples, all_scene_ids = {}, {}, {}, set()
    overlaps, division_overlaps, raw_scene_count, normalized_scene_count = [], [], 0, 0
    structural_sets = {}
    for split in ('train', 'opened-dev', 'sealed'):
        counts = collections.Counter()
        templates = collections.defaultdict(set)
        structures = collections.defaultdict(set)
        for line in (DATA / f'math.{split}.jsonl').open(encoding='utf-8'):
            row = json.loads(line)
            fact, node, division_pair = math_from_text(row)
            counts[row['category']] += 1
            expected_scene = 'math:' + hashlib.sha256(fact.encode()).hexdigest()
            assert row['scene_id'] == expected_scene, 'scene_id is not canonical fact hash'
            normalized_scene_count += 1
            if fact in all_facts and all_facts[fact][0] != split:
                overlaps.append({'splits': [all_facts[fact][0], split], 'scene_hash': expected_scene})
            all_facts[fact] = (split, row['id'])
            if division_pair:
                previous = broader_division.get(division_pair)
                kind = 'remainder' if fact.startswith('remainder:') else 'quotient'
                if previous and previous[0] != split and previous[1] != kind:
                    division_overlaps.append({'splits': [previous[0], split], 'kinds': [previous[1], kind],
                                              'ids': [previous[2], row['id']], 'pair_hash': hashlib.sha256(str(division_pair).encode()).hexdigest()})
                broader_division[division_pair] = (split, kind, row['id'])
            templates[row['category']].add(row['metadata']['template_id'])
            if node:
                def skeleton(n):
                    return 'N' if n[0] == 'number' else '(' + skeleton(n[1]) + n[0] + skeleton(n[2]) + ')'
                structures[row['category']].add(skeleton(node))
            if split != 'sealed':
                sample_key = (split, row['category'])
                if len(samples.setdefault(sample_key, [])) < 20:
                    samples[sample_key].append(row)
        structural_sets[split] = structures
        report['independent_math'][split] = {'rows': sum(counts.values()), 'families': dict(counts),
            'all_final_answers_and_trace_equations_recomputed': True,
            'templates_by_family': {k: sorted(v) for k, v in templates.items()},
            'structures_by_family': {k: sorted(v) for k, v in structures.items()}}
        print('math independent', split, sum(counts.values()), flush=True)
    report['math_fact_isolation'] = {'normalized_scene_hash_rows_verified': normalized_scene_count,
        'canonical_fact_cross_split_collisions': overlaps, 'underlying_division_pair_cross_format_collisions': division_overlaps,
        'note': 'Canonical facts keep commutative add/mul, reduced rational/decimal values, direct/trace/story together. Quotient versus quotient+remainder are separate canonical task kinds.'}
    report['math_samples_per_family'] = {split: {family: len(rows) for (s, family), rows in samples.items() if s == split}
                                          for split in ('train', 'opened-dev')}
    # Only author mutation checks below import the author's module; all primary
    # arithmetic, graph, scene/hash and heuristic calculations above/below are ours.
    sys.path.insert(0, str(ROOT / 'scripts'))
    import validate_rule_expansion as author
    mutations = collections.Counter()
    for (split, family), rows in samples.items():
        bad = copy.deepcopy(rows[0])
        if family.endswith('compare'):
            wrong = '小于' if bad['answer'] != '小于' else '大于'
        elif family == 'remainder': wrong = '商987654321，余数0'
        else: wrong = '987654321'
        bad['answer'] = wrong
        bad['messages'][1]['content'] = wrong
        try: author.validate_row(bad)
        except Exception: mutations['wrong_answers_rejected'] += 1
        else: mutations['wrong_answers_accepted'] += 1
    for split in ('train', 'opened-dev'):
        cell_scores = collections.defaultdict(collections.Counter)
        labels = collections.defaultdict(collections.Counter)
        groups = {}
        sample_groups = collections.defaultdict(list)
        topology_signatures = collections.defaultdict(set)
        for line in (DATA / f'reasoning.{split}.jsonl').open(encoding='utf-8'):
            row = json.loads(line)
            d = graph_from_text(row)
            cell = row['category'] + '/facts=' + str(d['facts'])
            scores = cell_scores[cell]
            scores['rows'] += 1
            for heuristic, prediction in d['predictions'].items(): scores[heuristic] += prediction == d['label']
            labels[cell][d['label']] += 1
            group = groups.setdefault(row['scene_id'], [])
            group.append(d['label'])
            # Degree/component signature independent of producer entity spelling.
            indeg, outdeg = collections.Counter(), collections.Counter()
            for a, b in d['edges']: outdeg[a] += 1; indeg[b] += 1
            degrees = tuple(sorted((indeg[x], outdeg[x]) for x in {n for e in d['edges'] for n in e}))
            topology_signatures[cell].add(str(degrees))
            if len(group) == 3 and len(sample_groups[cell]) < 20:
                assert sorted(group) == sorted(('是', '否', '无法确定'))
                sample_groups[cell].append(row['scene_id'])
        assert all(sorted(group) == sorted(('是', '否', '无法确定')) for group in groups.values())
        cells = {}
        for cell, scores in sorted(cell_scores.items()):
            count = scores.pop('rows')
            accuracy = {k: v / count for k, v in scores.items()}
            cells[cell] = {'rows': count, 'labels': dict(labels[cell]), 'heuristics': accuracy,
                'full_all3_sample_groups': len(sample_groups[cell]), 'degree_signatures': sorted(topology_signatures[cell])}
            for name, score in accuracy.items():
                if score > .5:
                    report['findings'].append({'severity': 'P1', 'kind': 'cell_shortcut_over_50_percent',
                        'split': split, 'cell': cell, 'heuristic': name, 'accuracy': score,
                        'consequence': 'Aggregated rule_evidence_ready conceals a failing shape/fact-count cell.'})
        report['independent_logic'][split] = {'rows': sum(c['rows'] for c in cells.values()),
            'all_actual_fact_closures_and_proof_edges_verified': True, 'complete_all3_scenes': len(groups), 'cells': cells}
        print('logic independent', split, len(groups), flush=True)
    # Hand-authored truth/proof counterexamples, and an explicit metadata boundary.
    def fixture(prompt, answer):
        return {'id': 'independent-mutation', 'capability': 'reasoning', 'subject': 'reasoning',
            'category': 'independent', 'scene_id': 'independent', 'split': 'train', 'answer': answer.rsplit('答案：', 1)[-1],
            'metadata': {}, 'messages': [{'role': 'user', 'content': prompt}, {'role': 'assistant', 'content': answer}]}
    counterexamples = [
        fixture('已知：甲比乙大；丙比乙大。问题：甲比丙大吗？只回答是、否或无法确定。', '是'),
        fixture('已知：甲比乙大；乙比丙大。问题：甲比丙大吗？请给出一条依据，最后写答案。', '依据：甲>丙；答案：是'),
        fixture('已知：甲比乙大；乙比丙大。问题：甲比丙大吗？只回答是、否或无法确定。', '无法确定'),
    ]
    for row in counterexamples:
        try: author.validate_row(row)
        except ValueError: mutations['false_logic_or_proof_rejected'] += 1
        else: mutations['false_logic_or_proof_accepted'] += 1
    malformed_metadata = next(iter(samples.values()))[0]
    malformed_metadata = copy.deepcopy(malformed_metadata)
    malformed_metadata['metadata']['template_id'] = 'not-the-actual-template'
    malformed_metadata['scene_id'] = 'not-the-actual-fact-hash'
    author.validate_row(malformed_metadata)
    mutations['fabricated_scene_template_metadata_accepted_by_row_validator'] += 1
    report['mutation_checks'] = dict(mutations)
    report['split_axis_assessment'] = {
        'numeric_fact_and_entities': 'Fresh direct evidence verifies declared canonical math facts; reasoning split pools are separately generated.',
        'structure': 'No structure-only holdout: every arithmetic operator skeleton and graph family is shared across splits.',
        'wording': 'Arithmetic expression headers and reasoning headers held out in opened-dev; word-story/remainder/comparison templates reused.',
        'causal_generalization': 'New numbers and new wording or entities are changed together, so these splits do not isolate each generalization axis.'}
    report['source_hashes'] = {name: digest(ROOT / 'scripts' / name) for name in
        ('build_rule_expansion.py', 'validate_rule_expansion.py', 'test_rule_expansion.py')}
    report['review_script_sha256'] = digest(Path(__file__))
    report['verdict'] = 'fail_shortcut_cell_gate; arithmetic_and_closure_correct_on_independent_recomputation'
    if OUT.exists(): raise FileExistsError(OUT)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'verdict': report['verdict'], 'findings': report['findings'], 'math_fact_isolation': report['math_fact_isolation'],
                      'mutations': report['mutation_checks']}, ensure_ascii=False, indent=2))


if __name__ == '__main__': main()
