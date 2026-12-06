"""Generate and verify offline elementary arithmetic algorithm traces."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import json
from math import gcd, lcm
from pathlib import Path
import random
import shutil

FAMILIES = (
    'integer-add', 'integer-sub', 'integer-mul', 'integer-div',
    'decimal-add', 'fraction-add', 'linear-x', 'rectangle-area',
)
COMMUTATIVE = {'integer-add', 'integer-mul', 'decimal-add', 'fraction-add', 'rectangle-area'}
SEED = 2026120501
SPLITS = {'train': 'train', 'dev': 'opened-dev', 'sealed': 'sealed'}
VOCABULARY = Path(__file__).resolve().parents[1] / 'out/elementary-training-prep-20261204-v1/reference/vocabulary.json'
ANCESTOR_CANDIDATES = (Path('data/elementary-core-coverage-v1/math'), Path('data/elementary-core-coverage-v2/math'))
# Keep the random streams used by the previous matched source so the new
# reservations, rather than a seed change, determine which cases are replaced.
MATCHING_SEED_NAMESPACE = f'{SEED}:v2'
PLACES = ('个位', '十位', '百位', '千位')
DECIMAL_PLACES = ('千分位', '百分位', '十分位') + PLACES
PROOF_REQUESTS = ('请写出计算过程。', '请说说你是怎么算的。', '请把你的计算步骤写出来。')

QUESTIONS = {
    'integer-add': (
        '请问{a}加{b}等于多少？', '帮我算一算，{a}和{b}的和是多少？', '{a}与{b}相加会得到多少？',
    ),
    'integer-sub': (
        '请算一算，{a}减{b}还剩多少？', '从{a}里减去{b}，结果是多少？', '{a}比{b}多多少？',
    ),
    'integer-mul': (
        '{a}乘{b}等于多少？', '帮我算算{a}和{b}相乘的结果。', '请问{a}和{b}的积是多少？',
    ),
    'integer-div': (
        '{a}除以{b}的商是多少？', '如果把{a}平均分成{b}份，每份是多少？', '请算一算{a}除以{b}等于多少。',
    ),
    'decimal-add': (
        '把{a}和{b}这两个小数加起来，得到多少？', '请算算小数{a}加{b}的结果。', '小数{a}与{b}的和是多少？',
    ),
    'fraction-add': (
        '两个分数{a}和{b}相加，化成最简形式是多少？', '请问{a}加{b}的和是多少？请写成最简分数。',
        '把分数{a}与{b}加起来，最简结果是什么？',
    ),
    'linear-x': (
        '有一个数x，加上{a}以后等于{b}。x是多少？', '方程里x加{a}等于{b}，请解出x。',
        'x和{a}的和是{b}，那么x等于多少？',
    ),
    'rectangle-area': (
        '一块长方形地，长{a}厘米，宽{b}厘米。面积是多少平方厘米？',
        '长方形的长是{a}厘米，宽是{b}厘米，求它的面积。',
        '一个长方形长{a}厘米、宽{b}厘米，它有多大面积？',
    ),
}


def random_operands(family, index, rng):
    level = index % 3 + 1
    lower, upper = 10**level, 10**(level + 1) - 1
    if family in ('integer-add', 'integer-sub'):
        a, b = rng.randint(lower, upper), rng.randint(lower, upper)
        return (max(a, b), min(a, b)) if family == 'integer-sub' else (a, b)
    if family == 'integer-mul':
        return rng.randint(lower, upper), rng.randint(10, 99) if index // 3 % 2 else rng.randint(2, 9)
    if family == 'integer-div':
        divisor = rng.randint(2, 9)
        low, high = ((1000, 3999), (4000, 6999), (7000, 9999))[level - 1]
        return rng.randint((low + divisor - 1) // divisor, high // divisor) * divisor, divisor
    if family == 'decimal-add':
        limit = 1000 * 10**(level - 1) - 1
        return tuple(decimal_text(rng.randint(1, limit)) for _ in range(2))
    if family == 'fraction-add':
        fractions = []
        for _ in range(2):
            denominator = rng.randint(2, (15, 25, 36)[level - 1])
            fractions.append(str(Fraction(rng.randint(1, denominator - 1), denominator)))
        return tuple(fractions)
    if family == 'linear-x':
        low, high = ((1000, 3999), (4000, 6999), (7000, 9999))[level - 1]
        return rng.randint(100, 999), rng.randint(low, high)
    low, high = ((1000, 3999), (4000, 6999), (7000, 9999))[level - 1]
    a, b = rng.randint(low, high), rng.randint(low, high)
    return max(a, b), min(a, b)


class FactSequence:
    """Deterministic coordinate lookup with fact-key partitions shared by all views."""

    def __init__(self, family, split, excluded):
        self.rng = random.Random(f'{SEED}:{family}:{split}')
        self.facts = []
        self.used = set()
        self.excluded = excluded
        self.low_digit_pools = {}

    def eligible_id(self, family, a, b, split):
        if family == 'integer-sub' and not any(x < y for x, y in zip(str(a), str(b))):
            return None
        canonical = sorted((a, b), key=Fraction) if family in COMMUTATIVE else (a, b)
        if self.excluded and (family, *map(Fraction, canonical)) in self.excluded:
            return None
        key = f'elementary-core-math-v3:{family}:{canonical[0]}:{canonical[1]}'
        bucket = int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], 'big') % 12
        partition = 'train' if bucket < 10 else ('opened-dev' if bucket == 10 else 'sealed')
        return key if partition == split and key not in self.used else None

    def low_digit_fact(self, family, split, multiplier_two_digits):
        if multiplier_two_digits not in self.low_digit_pools:
            options = []
            for a in range(10, 100):
                if family == 'integer-sub':
                    partners = range(10, a)
                elif family == 'integer-mul' and not multiplier_two_digits:
                    partners = range(2, 10)
                else:
                    partners = range(a, 100)
                for b in partners:
                    key = self.eligible_id(family, a, b, split)
                    if key is not None:
                        options.append((a, b, key, 1))
            self.rng.shuffle(options)
            self.low_digit_pools[multiplier_two_digits] = options
        options = self.low_digit_pools[multiplier_two_digits]
        if options:
            return options.pop()
        return None

    def at(self, family, index, split):
        while len(self.facts) <= index:
            coordinate = len(self.facts)
            if split != 'train' and coordinate % 3 == 0 and family in ('integer-add', 'integer-sub', 'integer-mul'):
                two_digits = family == 'integer-mul' and coordinate // 3 % 2 == 1
                low = self.low_digit_fact(family, split, two_digits)
                if low is not None:
                    self.facts.append(low)
                    self.used.add(low[2])
                    continue
                # Historical corpora can exhaust narrow number pools. Keep the
                # exact same arithmetic family and use an actually unseen wider key.
                coordinate += 1 + coordinate // 3 % 2
            for _ in range(20000):
                a, b = random_operands(family, coordinate, self.rng)
                key = self.eligible_id(family, a, b, split)
                if key is None:
                    continue
                self.used.add(key)
                self.facts.append((a, b, key, coordinate % 3 + 1))
                break
            else:
                raise ValueError(f'cannot allocate another distinct primitive for {family}/{split} at {len(self.facts)}')
        return self.facts[index]


SEQUENCES = {}


def decimal_text(scaled):
    return f'{scaled // 1000}.{scaled % 1000:03d}'


def addition_trace(a, b, width, places):
    steps = []
    carry = 0
    for position, (x, y) in enumerate(zip(reversed(f'{a:0{width}d}'), reversed(f'{b:0{width}d}'))):
        total = int(x) + int(y) + carry
        next_carry, digit = divmod(total, 10)
        steps.append(f'{places[position]}：{x}+{y}+{carry}={total}，写{digit}进{next_carry}')
        carry = next_carry
    if carry:
        steps.append(f'最高位再写{carry}')
    return steps


def subtraction_trace(a, b):
    steps = []
    repay = 0
    for position, (x, y) in enumerate(zip(reversed(str(a)), reversed(str(b)))):
        borrow = int(int(x) - repay < int(y))
        result = int(x) + 10 * borrow - repay - int(y)
        steps.append(f'{PLACES[position]}：{x}+10×{borrow}-{repay}-{y}={result}，借{borrow}')
        repay = borrow
    return steps


def multiplication_trace(a, b):
    if b < 10:
        steps = []
        carry = 0
        for place, text in zip(PLACES, reversed(str(a))):
            total = int(text) * b + carry
            next_carry, digit = divmod(total, 10)
            steps.append(f'{place}：{text}×{b}+{carry}={total}，写{digit}进{next_carry}')
            carry = next_carry
        if carry:
            steps.append(f'最高位再写{carry}')
        return steps
    steps, products = [], []
    for position, digit in enumerate(map(int, reversed(str(b)))):
        scale = 10**position
        product = a * digit * scale
        products.append(str(product))
        calculation = f'{a}×{digit}' if position == 0 else f'{a}×{digit}×{scale}'
        steps.append(f'乘数{PLACES[position]}：{calculation}={product}')
    steps.append(f'部分积相加：{"+".join(products)}={a * b}')
    return steps


def division_trace(a, b):
    steps = []
    remainder = 0
    for position, digit in enumerate(map(int, str(a))):
        current = remainder * 10 + digit
        quotient, remainder = divmod(current, b)
        steps.append(f'{PLACES[3 - position]}：{current}÷{b}商{quotient}，{current}-{b}×{quotient}={remainder}，余{remainder}')
    return steps


def solution(family, a, b):
    if family == 'integer-add':
        return ['从个位开始相加'] + addition_trace(a, b, len(str(a)), PLACES), str(a + b)
    if family == 'integer-sub':
        return ['从个位开始，向左边借1当10，被右边借过就先减1'] + subtraction_trace(a, b), str(a - b)
    if family == 'integer-mul':
        return multiplication_trace(a, b), str(a * b)
    if family == 'integer-div':
        return ['从左边开始除，每次把余数和下一位合起来'] + division_trace(a, b), str(a // b)
    if family == 'decimal-add':
        x, y = (int(value.replace('.', '')) for value in (a, b))
        width = max(len(a), len(b)) - 1
        return ['小数点对齐，从千分位开始相加'] + addition_trace(x, y, width, DECIMAL_PLACES), decimal_text(x + y)
    if family == 'fraction-add':
        x, y = Fraction(a), Fraction(b)
        common = lcm(x.denominator, y.denominator)
        first, second = (f.numerator * (common // f.denominator) for f in (x, y))
        numerator = first + second
        reduced = Fraction(numerator, common)
        return [f'用{common}作公分母', f'通分：{a}={first}/{common}，{b}={second}/{common}',
                f'分子相加：{first}+{second}={numerator}，得到{numerator}/{common}，化简得{reduced}'], str(reduced)
    if family == 'linear-x':
        return [f'等式两边同时减去{a}，x={b}-{a}={b - a}', f'验算：{b - a}+{a}={b}'], str(b - a)
    return ['面积等于长乘宽'] + multiplication_trace(a, b), f'{a * b}平方厘米'


def build_row(family, index, split, mode, excluded=frozenset()):
    """Build one view without placing family, difficulty, or partition in the text."""
    split = SPLITS.get(split, split)
    if family not in FAMILIES or split not in SPLITS.values() or mode not in ('natural', 'proof'):
        raise ValueError('unknown arithmetic family, split, or mode')
    if type(index) is not int or index < 0:
        raise ValueError('index must be a nonnegative integer')
    sequence_key = (family, split, excluded)
    if sequence_key not in SEQUENCES:
        SEQUENCES[sequence_key] = FactSequence(family, split, excluded)
    a, b, _, _ = SEQUENCES[sequence_key].at(family, index, split)
    return render_row(family, a, b, index, split, mode)


def render_row(family, a, b, index, split, mode, history=None, reservations=None):
    from validate_elementary_algorithm_math import (
        encode_equation, equation_key, expected_fact_id, primitive, visible_cohort, visible_level,
    )

    key = primitive(family, a, b)
    fact = expected_fact_id(key)
    equation = equation_key(key)
    wording = index // 3 % len(QUESTIONS[family])
    question = QUESTIONS[family][wording].format(a=a, b=b)
    if mode == 'proof':
        question += PROOF_REQUESTS[(index + wording) % len(PROOF_REQUESTS)]
    steps, answer = solution(family, a, b)
    trace = '；'.join(steps) + '；答案：'
    return {
        'schema': 'tinygpt-course-row-v1', 'id': f'{fact}:{mode}',
        'capability': 'math' if mode == 'natural' else 'cot', 'subject': 'math',
        'category': family, 'format': 'trace',
        'messages': [{'role': 'user', 'content': question}, {'role': 'assistant', 'content': trace + answer + '。'}],
        'answer': answer, 'answer_spans': [{'message_index': 1, 'start': len(trace), 'end': len(trace) + len(answer)}],
        'source_document_id': fact, 'fact_id': fact, 'source_origin_class': 'new', 'split': split,
        'quality_status': 'programmatically-verified-actual-text', 'training_ready': False, 'deployment': False,
        'metadata': {'offline_family': family, 'level': visible_level(family, str(a), str(b)), 'view': mode,
                     'parameters': {'a': a, 'b': b},
                     'learning_kind': 'rule', 'synthetic': True, 'teacher_generated': False,
                     'cohort': visible_cohort(family, str(a)), 'equation_family_id': encode_equation(equation),
                     'critical_values': ['平方厘米'] if family == 'rectangle-area' else [],
                     'prior_source_rows': history.exposure(key) if history is not None else [],
                     'ancestor_candidate_partitions': reservations.locations(equation) if reservations is not None else {}},
        'provenance': {'method': 'offline-programmatic-generation', 'generator': Path(__file__).name, 'seed': SEED},
    }


def candidate_fold(equation, history):
    from validate_elementary_algorithm_math import encode_equation

    if equation in history.prior_equations:
        return 'train'
    digest = hashlib.sha256(encode_equation(equation).encode()).digest()
    bucket = int.from_bytes(digest[:4], 'big') % 12
    return 'train' if bucket < 10 else ('dev' if bucket == 10 else 'sealed')


def sample_common(family, split, wanted, history, reservations, selected_equations, rng):
    from validate_elementary_algorithm_math import equation_key, joint_profile, primitive, verify_solution, visible_cohort

    candidates = defaultdict(list)
    found = set()
    depth = max(wanted * 6, 120)
    for attempt in range(max(depth * 75, 12000)):
        a, b = random_operands(family, attempt, rng)
        if visible_cohort(family, str(a)) != 'common_domain':
            continue
        if family == 'integer-sub' and not any(x < y for x, y in zip(str(a), str(b))):
            continue
        key = primitive(family, a, b)
        equation = equation_key(key)
        if (equation in found or equation in selected_equations or equation in history.panel_equations
                or key in history.panel_literals or candidate_fold(equation, history) != split
                or not reservations.permits(equation, split)):
            continue
        if split != 'train' and key in history.prior_literals:
            continue
        steps, answer = solution(family, a, b)
        response = '；'.join(steps) + '；答案：' + answer + '。'
        _, _, measures = verify_solution(family, str(a), str(b), response)
        profile = joint_profile((str(a), str(b)), measures)
        candidates[profile].append((a, b, equation))
        found.add(equation)
        if len(found) == depth:
            break
    return candidates


def sample_fit(family, count, history, reservations, selected_equations, rng):
    from validate_elementary_algorithm_math import equation_key, primitive

    if not count:
        return []
    options = []
    for a in range(10, 100):
        if family == 'integer-add':
            partners = range(a, 100)
        elif family == 'integer-sub':
            partners = range(10, a)
        else:
            partners = range(2, 100)
        for b in partners:
            if family == 'integer-sub' and a % 10 >= b % 10:
                continue
            key = primitive(family, a, b)
            equation = equation_key(key)
            if (equation in history.prior_equations and equation not in history.panel_equations
                    and key not in history.panel_literals and equation not in selected_equations
                    and reservations.permits(equation, 'train')):
                options.append((a, b, equation))
    rng.shuffle(options)
    result, seen = [], set()
    for candidate in options:
        if candidate[2] not in seen:
            result.append(candidate)
            seen.add(candidate[2])
            if len(result) == count:
                return result
    raise ValueError(f'{family} fit_cohort quota {count} exceeds {len(result)} historically observed two-digit equation families')


def matched_quota(family, pools, required):
    total_units = gcd(*required.values())
    units = {split: count // total_units for split, count in required.items()}
    intersect = set.intersection(*(set(pool) for pool in pools.values()))
    capacity = {profile: min(len(pools[split][profile]) // unit for split, unit in units.items())
                for profile in intersect}
    capacity = {profile: count for profile, count in capacity.items() if count}
    if sum(capacity.values()) < total_units:
        raise ValueError(f'{family} common-domain quota {total_units} joint units exceeds finite matched capacity {sum(capacity.values())}')
    base = {profile: len(pools['train'][profile]) for profile in capacity}
    base_total = sum(base.values())
    allocations = Counter()
    if len(capacity) <= total_units:
        allocations.update(capacity.keys())
    while sum(allocations.values()) < total_units:
        chosen = max((profile for profile, bound in capacity.items() if allocations[profile] < bound),
                     key=lambda profile: (base[profile] * total_units - allocations[profile] * base_total, profile))
        allocations[chosen] += 1
    return {split: {profile: count * unit for profile, count in sorted(allocations.items())} for split, unit in units.items()}


def matched_partitions(counts, history, reservations):
    from validate_elementary_algorithm_math import LOW_WIDTH_FAMILIES

    result, plan = {split: [] for split in counts}, {}
    selected_equations = set()
    for family in FAMILIES:
        fit_count = counts['train'] // 5 if family in LOW_WIDTH_FAMILIES else 0
        fit = sample_fit(family, fit_count, history, reservations, selected_equations,
                         random.Random(f'{MATCHING_SEED_NAMESPACE}:{family}:fit'))
        selected_equations.update(candidate[2] for candidate in fit)
        wanted = {**counts, 'train': counts['train'] - fit_count}
        pools = {split: sample_common(family, split, count, history, reservations, selected_equations,
                                      random.Random(f'{MATCHING_SEED_NAMESPACE}:{family}:{split}')) for split, count in wanted.items()}
        quotas = matched_quota(family, pools, wanted)
        plan[family] = {'fit_cohort_train_facts': fit_count, 'common_domain_facts': wanted, 'common_domain_joint_facts': quotas}
        for split, rows in result.items():
            chosen = [case for profile, count in quotas[split].items() for case in pools[split][profile][:count]]
            if split == 'train':
                chosen.extend(fit)
            random.Random(f'{MATCHING_SEED_NAMESPACE}:{family}:{split}:order').shuffle(chosen)
            for index, (a, b, equation) in enumerate(chosen):
                if equation in selected_equations and (a, b, equation) not in fit:
                    raise ValueError(f'{family} produced a duplicate equation family')
                selected_equations.add(equation)
                rows.extend(render_row(family, a, b, index, SPLITS[split], mode, history, reservations) for mode in ('natural', 'proof'))
    return result, plan


def build_corpus(out, train=1000, dev=100, sealed=100, vocabulary=VOCABULARY, previous_sources=(), previous_candidates=()):
    from validate_elementary_algorithm_math import SOURCE_VERSION, read_candidate_reservations, read_history, validate_partition

    out = Path(out)
    if out.exists():
        raise FileExistsError(out)
    counts = {'train': train, 'dev': dev, 'sealed': sealed}
    if any(type(value) is not int or value < 1 for value in counts.values()):
        raise ValueError('partition counts must be positive integers')
    reservations = read_candidate_reservations(previous_candidates)
    history = read_history(previous_sources)
    partitions, planned_distribution = matched_partitions(counts, history, reservations)
    inventory = validate_partition(partitions, vocabulary=vocabulary, history=history, enforce_matching=True, reservations=reservations)
    if inventory['oov_character_counts']:
        raise ValueError('actual text contains characters absent from the supplied vocabulary: '
                         + str(inventory['oov_character_counts']))
    out.mkdir(parents=True, exist_ok=False)
    files = {}
    for name, rows in partitions.items():
        path = out / f'{name}.jsonl'
        with path.open('w', encoding='utf-8', newline='\n') as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
        files[path.name] = {'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'rows': len(rows)}
    source = Path(__file__)
    code_paths = [source.with_name(name) for name in ('build_elementary_algorithm_math.py',
                  'validate_elementary_algorithm_math.py', 'test_elementary_algorithm_math.py')]
    snapshot = out / 'source-snapshot'
    snapshot.mkdir()
    for path in code_paths:
        shutil.copyfile(path, snapshot / path.name)
    manifest = {
        'version': SOURCE_VERSION, 'seed': SEED, 'facts_per_family_by_split': counts,
        'student_updates': 0, 'deployment': False, 'training_ready': False,
        'split_policy': 'SHA256 equation-family fold for unobserved keys, then exact joint-profile selection; fit is train-only',
        'source_code_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in code_paths},
        'source_snapshot': 'source-snapshot', 'planned_distribution': planned_distribution,
        'ancestor_candidate_reservations': {
            'policy': 'actual-question equations in prior candidate versions keep their single prior partition; conflicted equations are excluded',
            'exposure_unit': 'candidate partition assignment, not observed training source rows or optimizer visits',
            'versions': reservations.records, 'reserved_equations': len(reservations.assigned),
            'conflict_equations': sum(len(splits) > 1 for splits in reservations.assigned.values()),
            'ancestor_overlaps': reservations.ancestor_overlaps(),
        },
        'vocabulary_sha256': hashlib.sha256(Path(vocabulary).read_bytes()).hexdigest(),
        'prior_source_exclusions': {
            'policy': 'exclude actual panel literal/complete equation keys from all; previous training literal/equation keys from novel dev/sealed',
            'sources': history.records, 'panel_literal_keys': len(history.panel_literals), 'panel_equation_keys': len(history.panel_equations),
            'prior_literal_keys': len(history.prior_literals), 'prior_equation_keys': len(history.prior_equations),
            'exposure_unit': 'source row observations per frozen source; source overlap and actual optimizer visits are not summed',
        },
        'files': files, **inventory,
    }
    (out / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--train', type=int, default=1000, help='Training facts per family.')
    parser.add_argument('--dev', type=int, default=100, help='Opened development facts per family.')
    parser.add_argument('--sealed', type=int, default=100, help='Sealed facts per family.')
    parser.add_argument('--vocabulary', type=Path, default=VOCABULARY)
    parser.add_argument('--exclude-census', type=Path, action='append', default=[])
    parser.add_argument('--exclude-panel', type=Path, action='append', default=[])
    parser.add_argument('--exclude-legacy', type=Path, action='append', default=[])
    parser.add_argument('--reserve-candidate-version', type=Path, action='append', help='Read an additional ancestor candidate directory.')
    args = parser.parse_args()
    previous = [(scope, file) for scope, paths in (('census', args.exclude_census), ('panel', args.exclude_panel),
                                                   ('legacy', args.exclude_legacy)) for file in paths]
    result = build_corpus(args.out or Path('data/elementary-core-coverage-v3/math'), args.train, args.dev, args.sealed,
                          vocabulary=args.vocabulary, previous_sources=previous,
                          previous_candidates=ANCESTOR_CANDIDATES + tuple(args.reserve_candidate_version or ()))
    print(json.dumps(result, ensure_ascii=False, indent=2))
