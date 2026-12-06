"""Check actual elementary arithmetic prompts and every claimed calculation offline."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re


TAGS = ('【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】')
PARTITIONS = {'train': 'train', 'dev': 'opened-dev', 'sealed': 'sealed'}
SOURCE_VERSION = 'elementary-core-coverage-math-v3'
COMMUTATIVE = {'integer-add', 'integer-mul', 'decimal-add', 'fraction-add', 'rectangle-area'}
NUM = r'[0-9]+'
DEC = r'[0-9]+\.[0-9]{3}'
FRAC = r'[0-9]+/[1-9][0-9]*'
MODE_SUFFIX = re.compile(r'(?:请写出计算过程。|请说说你是怎么算的。|请把你的计算步骤写出来。)$')
QUESTIONS = {
    'integer-add': (NUM, r'(?:请问@加@等于多少？|帮我算一算，@和@的和是多少？|@与@相加会得到多少？)'),
    'integer-sub': (NUM, r'(?:请算一算，@减@还剩多少？|从@里减去@，结果是多少？|@比@多多少？)'),
    'integer-mul': (NUM, r'(?:@乘@等于多少？|帮我算算@和@相乘的结果。|请问@和@的积是多少？)'),
    'integer-div': (NUM, r'(?:@除以@的商是多少？|如果把@平均分成@份，每份是多少？|请算一算@除以@等于多少。)'),
    'decimal-add': (DEC, r'(?:把@和@这两个小数加起来，得到多少？|请算算小数@加@的结果。|小数@与@的和是多少？)'),
    'fraction-add': (FRAC, r'(?:两个分数@和@相加，化成最简形式是多少？|请问@加@的和是多少？请写成最简分数。|把分数@与@加起来，最简结果是什么？)'),
    'linear-x': (NUM, r'(?:有一个数x，加上@以后等于@。x是多少？|方程里x加@等于@，请解出x。|x和@的和是@，那么x等于多少？)'),
    'rectangle-area': (NUM, r'(?:一块长方形地，长@厘米，宽@厘米。面积是多少平方厘米？|长方形的长是@厘米，宽是@厘米，求它的面积。|一个长方形长@厘米、宽@厘米，它有多大面积？)'),
}
PATTERNS = {family: re.compile(pattern.replace('@', f'({number})')) for family, (number, pattern) in QUESTIONS.items()}
INTEGER_PLACES = ('个位', '十位', '百位', '千位')
DECIMAL_PLACES = ('千分位', '百分位', '十分位', '个位', '十位', '百位')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def parse_question(question):
    suffix = MODE_SUFFIX.search(question)
    natural = question[:suffix.start()] if suffix else question
    for family, pattern in PATTERNS.items():
        match = pattern.fullmatch(natural)
        if match:
            a, b = (text for text in match.groups() if text is not None)
            return family, a, b, 'proof' if suffix else 'natural'
    raise ValueError('unexpected actual arithmetic question')


def primitive(family, a, b):
    operands = tuple(Fraction(value) for value in (a, b))
    if family in COMMUTATIVE:
        operands = tuple(sorted(operands))
    return family, *operands


def equation_key(key):
    """Canonicalize calculations that reveal the same complete equation."""
    family, a, b = key
    if family in ('integer-add', 'decimal-add', 'fraction-add'):
        return 'sum', *sorted((a, b))
    if family == 'integer-sub':
        return 'sum', *sorted((b, a - b))
    if family == 'linear-x':
        return 'sum', *sorted((a, b - a))
    if family in ('integer-mul', 'rectangle-area'):
        return 'product', *sorted((a, b))
    if b and (a / b).denominator == 1:
        return 'product', *sorted((b, a / b))
    return None


def encode_equation(key):
    return ':'.join(map(str, key))


LOW_WIDTH_FAMILIES = {'integer-add', 'integer-sub', 'integer-mul'}


def visible_level(family, a, b):
    if family in LOW_WIDTH_FAMILIES:
        return len(a) - 1
    if family == 'fraction-add':
        hardest = max(Fraction(a).denominator, Fraction(b).denominator)
        return 1 + int(hardest > 15) + int(hardest > 25)
    if family == 'decimal-add':
        hardest = max(Fraction(a), Fraction(b))
        return 1 + int(hardest >= 1) + int(hardest >= 10)
    width_control = int(a) if family in ('integer-div', 'rectangle-area') else int(b)
    return 1 + int(width_control >= 4000) + int(width_control >= 7000)


def visible_cohort(family, a):
    return 'fit_cohort' if family in LOW_WIDTH_FAMILIES and len(a) == 2 else 'common_domain'


OLD_BINARY = {'+': 'add', '加': 'add', '-': 'sub', '减': 'sub', '减去': 'sub',
              '×': 'mul', '*': 'mul', '乘': 'mul', '÷': 'div', '除以': 'div'}
OLD_BINARY_NAMES = {'add': 'add', 'sub': 'sub', 'subtract': 'sub', 'mul': 'mul', 'multiply': 'mul',
                    'div': 'div', 'divide': 'div'}
OLD_NUMBER = r'(?:[0-9]+分之[0-9]+|[0-9]+/[0-9]+|[0-9]+(?:\.[0-9]+)?)'
OLD_BINARY_PATTERN = re.compile(rf'({OLD_NUMBER})\s*(加|减去|减|乘|除以|[+×*÷-])\s*({OLD_NUMBER})')


def old_values(operation, a, b, kind=None):
    if operation == 'add':
        if kind == 'fraction' or '/' in a or '/' in b:
            return primitive('fraction-add', a, b)
        if kind == 'decimal' or '.' in a or '.' in b:
            return primitive('decimal-add', a, b)
        return primitive('integer-add', a, b)
    if operation in ('area', 'linear'):
        return primitive({'area': 'rectangle-area', 'linear': 'linear-x'}[operation], a, b)
    if kind in (None, 'integer') and a.isascii() and a.isdecimal() and b.isascii() and b.isdecimal():
        return primitive('integer-' + operation, a, b)
    return None


def old_question_key(question):
    # The old paper number is not an operand. Multi-operation problems do not
    # become standalone primitives by accidentally matching a substring.
    question = re.sub(r'题纸编号[0-9]+，这个编号不参与计算。', '', question)
    question = re.sub(r'(\d+)分之(\d+)', r'\2/\1', question)
    if question.count('分之') or len(re.findall(OLD_NUMBER, question)) != 2:
        return None
    if match := re.search(r'x\s*(?:加|\+)\s*([0-9]+)\s*(?:等于|=)\s*([0-9]+)', question):
        return old_values('linear', *match.groups())
    if match := re.search(r'长方形[^0-9]*([0-9]+)[^0-9]*?(?:宽|短边)[^0-9]*([0-9]+).*面积', question):
        return old_values('area', *match.groups())
    if match := OLD_BINARY_PATTERN.search(question):
        a, operation, b = match.groups()
        return old_values(OLD_BINARY[operation], a, b)
    if match := re.search(rf'({OLD_NUMBER})\s*[/／]\s*({OLD_NUMBER})(?=[=等。？?]|$)', question):
        return old_values('div', *match.groups())
    for operation, pattern in (
        ('add', rf'({OLD_NUMBER})(?:和|与)({OLD_NUMBER})(?:加起来|相加|的和)'),
        ('sub', r'(?:书|有|共)([0-9]+)页[^0-9]*([0-9]+)页[^0-9]*(?:还剩|没读)'),
        ('mul', r'([0-9]+)元[^0-9]*买(?:了)?([0-9]+)本'),
        ('div', r'([0-9]+)[^0-9]*平均分(?:给|成)?([0-9]+)'),
    ):
        if match := re.search(pattern, question):
            return old_values(operation, *match.groups())
    return None


def census_key(row):
    family = row.get('family')
    raw_operands = row.get('operand_literals', [])
    if len(raw_operands) != 2:
        return None
    if family == 'rectangle_area':
        return old_values('area', *raw_operands)
    if family == 'linear_x':
        return old_values('linear', *raw_operands)
    operation = OLD_BINARY_NAMES.get(row.get('operation'))
    if operation is not None:
        return old_values(operation, *raw_operands, row.get('kind'))
    return None


def scan_source(path, scope):
    """Parse the 8 families where actual prior operands can be recovered."""
    require(scope in ('census', 'panel', 'legacy'), 'unknown prior source scope')
    path = Path(path)
    digest = hashlib.sha256()
    literals, equations = Counter(), Counter()
    per_family = Counter()
    record = Counter()
    with path.open('rb') as stream:
        for line in stream:
            digest.update(line)
            record['rows'] += 1
            row = json.loads(line)
            if scope == 'census':
                if row.get('family') == 'unknown':
                    record['census_unknown_rows'] += 1
                key = census_key(row)
                row_keys = {key} if key is not None else set()
            else:
                visible = [message.get('content', '') for message in row.get('messages', []) if message.get('role') == 'user']
                if not visible and row.get('question'):
                    visible = [row['question']]
                relevant = row.get('capability') == 'math' or scope == 'panel'
                if relevant:
                    record['math_candidate_rows'] += 1
                row_keys = set()
                for question in visible:
                    key = old_question_key(question)
                    if key is not None:
                        row_keys.add(key)
                if not row_keys and relevant:
                    record['math_candidate_rows_without_recovered_key'] += 1
            if row_keys:
                literals.update(row_keys)
                equations.update({equation for key in row_keys if (equation := equation_key(key)) is not None})
                per_family.update(key[0] for key in row_keys)
                record['rows_with_recovered_keys'] += 1
    return literals, equations, {
        'scope': scope, 'path': str(path.resolve()), 'sha256': digest.hexdigest(), **record,
        'unique_keys': len(literals), 'unique_equation_keys': len(equations), 'recovered_keys_by_family': dict(per_family),
    }


def exclusions_from_source(path, scope):
    literals, _, record = scan_source(path, scope)
    return frozenset(literals), record


class History:
    def __init__(self, sources):
        self.entries = []
        self.panel_equations = set()
        self.prior_equations = set()
        self.panel_literals = set()
        self.prior_literals = set()
        for scope, path in sources:
            literals, equations, record = scan_source(path, scope)
            self.entries.append((record, literals, equations))
            if scope == 'panel':
                self.panel_equations.update(equations)
                self.panel_literals.update(literals)
            else:
                self.prior_equations.update(equations)
                self.prior_literals.update(literals)

    @property
    def records(self):
        return [record for record, _, _ in self.entries]

    def exposure(self, key):
        equation = equation_key(key)
        return [
            {'source_sha256': record['sha256'], 'scope': record['scope'],
             'literal_rows': literals[key], 'equation_rows': equations[equation]}
            for record, literals, equations in self.entries if record['scope'] != 'panel'
        ]


def read_history(sources):
    return History(sources)


def overlap_matrix(left, right):
    return {prior: {current: len(left[prior] & right[current]) for current in PARTITIONS} for prior in PARTITIONS}


class CandidateReservations:
    def __init__(self, directories):
        self.records, self.versions = [], {}
        self.assigned = defaultdict(set)
        for directory in directories:
            directory = Path(directory).resolve()
            manifest_bytes = (directory / 'manifest.json').read_bytes()
            manifest = json.loads(manifest_bytes)
            version = manifest.get('version', '')
            require(version.startswith('elementary-core-coverage-math-') and version not in self.versions,
                    'invalid or repeated ancestor candidate version')
            entries, literal_splits, equation_splits = {}, {}, {}
            for split, source_split in PARTITIONS.items():
                name = f'{split}.jsonl'
                raw = (directory / name).read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                expected = manifest['files'][name]
                require(digest == expected['sha256'], f'{version} {name} candidate SHA256 mismatch')
                rows, literals, equations = 0, set(), set()
                for line in raw.splitlines():
                    row = json.loads(line)
                    messages = row['messages']
                    require(row['split'] == source_split and messages[0]['role'] == 'user', 'ancestor candidate split or role mismatch')
                    family, a, b, _ = parse_question(messages[0]['content'])
                    key = primitive(family, a, b)
                    equation = equation_key(key)
                    require(equation is not None, 'ancestor candidate question has no exact equation')
                    literals.add(key)
                    equations.add(equation)
                    rows += 1
                require(rows == expected['rows'], f'{version} {name} ancestor row count mismatch')
                entries[name] = {'sha256': digest, 'rows': rows, 'literal_keys': len(literals), 'equation_keys': len(equations)}
                literal_splits[split], equation_splits[split] = literals, equations
                for equation in equations:
                    self.assigned[equation].add(split)
            self.versions[version] = (literal_splits, equation_splits)
            self.records.append({'version': version, 'directory': str(directory),
                                 'manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(), 'files': entries})

    def permits(self, equation, split):
        return self.assigned.get(equation, {split}) == {split}

    def locations(self, equation):
        return {version: [split for split in PARTITIONS if equation in equations[split]]
                for version, (_, equations) in self.versions.items() if any(equation in keys for keys in equations.values())}

    def ancestor_overlaps(self):
        versions = list(self.versions.items())
        return {f'{left_version}->{right_version}': {
            'literal': overlap_matrix(left_literals, right_literals), 'equation': overlap_matrix(left_eq, right_eq),
        } for index, (left_version, (left_literals, left_eq)) in enumerate(versions)
            for right_version, (right_literals, right_eq) in versions[index + 1:]}

    def current_overlaps(self, facts):
        literals, equations = ({split: set() for split in PARTITIONS} for _ in range(2))
        for key, (split, _) in facts.items():
            literals[split].add(key)
            equations[split].add(equation_key(key))
        return {version: {'literal': overlap_matrix(old_literals, literals), 'equation': overlap_matrix(old_equations, equations)}
                for version, (old_literals, old_equations) in self.versions.items()}


def read_candidate_reservations(directories):
    return CandidateReservations(directories)


def expected_fact_id(key):
    family, a, b = key
    if family == 'decimal-add':
        def operand_text(value):
            milli = value * 1000
            return f'{milli.numerator // 1000}.{milli.numerator % 1000:03d}'
        a, b = operand_text(a), operand_text(b)
    return f'elementary-core-math-v3:{family}:{a}:{b}'


def numbers(pattern, text):
    match = re.fullmatch(pattern, text)
    require(match is not None, 'malformed or absent arithmetic step')
    return tuple(map(int, match.groups()))


def verify_add(steps, a, b, places):
    carry, reconstructed, carries = 0, 0, 0
    require(steps and len(steps) in (len(places), len(places) + 1), 'missing or extra addition columns')
    for index, place in enumerate(places):
        scale = 10**index
        x, y, incoming, total, digit, outgoing = numbers(
            rf'{place}：([0-9])\+([0-9])\+([01])=({NUM})，写([0-9])进([01])', steps[index])
        require((x, y, incoming) == (a // scale % 10, b // scale % 10, carry), 'unbound addition digit or carry')
        require(x + y + incoming == total == digit + 10 * outgoing, 'incorrect addition result or carry')
        reconstructed += digit * scale
        carries += outgoing
        carry = outgoing
    if carry:
        require(steps[len(places):] == ['最高位再写1'], 'missing final carry')
        reconstructed += 10**len(places)
    else:
        require(len(steps) == len(places), 'extra final carry')
    require(reconstructed == a + b, 'addition columns reconstruct the wrong number')
    return carries


def verify_subtraction(steps, a, b, places):
    last_borrow, reconstructed, borrows = 0, 0, 0
    require(len(steps) == len(places), 'missing or extra subtraction columns')
    for index, (place, step) in enumerate(zip(places, steps)):
        scale = 10**index
        x, loan, incoming, y, digit, outgoing = numbers(
            rf'{place}：([0-9])\+10×([01])-([01])-([0-9])=([0-9])，借([01])', step)
        require((x, y, incoming) == (a // scale % 10, b // scale % 10, last_borrow), 'unbound subtraction digit or borrow')
        require(loan == outgoing and x + 10 * loan == incoming + y + digit, 'incorrect borrow or subtraction column')
        reconstructed += digit * scale
        borrows += outgoing
        last_borrow = outgoing
    require(not last_borrow and borrows and reconstructed == a - b, 'incorrect loan chain or result')
    return borrows


def verify_products(steps, a, b):
    if b < 10:
        width, carry, reconstructed, carry_columns = len(str(a)), 0, 0, 0
        require(len(steps) in (width, width + 1), 'missing or extra single-digit multiplication columns')
        for index, place in enumerate(INTEGER_PLACES[:width]):
            digit, multiplier, incoming, total, written, outgoing = numbers(
                rf'{place}：([0-9])×([0-9])\+([0-9])=({NUM})，写([0-9])进([0-9])', steps[index])
            scale = 10**index
            require((digit, multiplier, incoming) == (a // scale % 10, b, carry), 'unbound multiplication digit or carry')
            require(digit * multiplier + incoming == total == written + 10 * outgoing, 'wrong multiplication carry')
            carry = outgoing
            carry_columns += bool(outgoing)
            reconstructed += written * scale
        require(steps[width:] == ([f'最高位再写{carry}'] if carry else []), 'wrong final multiplication carry')
        require(reconstructed + carry * 10**width == a * b, 'multiplication columns reconstruct the wrong number')
        return {'multiplication_carry_columns': carry_columns}
    width = len(str(b))
    require(len(steps) == width + 1, 'missing or extra multiplication partial products')
    products = []
    for index, step in enumerate(steps[:width]):
        place = INTEGER_PLACES[index]
        if index == 0:
            multiplicand, digit, product = numbers(rf'乘数{place}：({NUM})×([0-9])=({NUM})', step)
            written_scale = 1
        else:
            multiplicand, digit, written_scale, product = numbers(rf'乘数{place}：({NUM})×([0-9])×({NUM})=({NUM})', step)
        expected_scale = 10**index
        require((multiplicand, digit, written_scale) == (a, b // expected_scale % 10, expected_scale), 'unbound partial-product operand or place')
        require(multiplicand * digit * written_scale == product, 'incorrect partial product')
        products.append(product)
    match = re.fullmatch(r'部分积相加：([0-9]+(?:\+[0-9]+)+)=([0-9]+)', steps[-1])
    require(match is not None, 'missing partial product sum')
    addends = list(map(int, match[1].split('+')))
    require(addends == products and sum(addends) == int(match[2]), 'partial product sum does not bind or compute')
    require(sum(products) == a * b, 'partial products reconstruct the wrong number')
    return {'zero_partial_products': products.count(0)}


def verify_division(steps, a, b):
    quotient_prefix = 0
    nonzero_remainders, interior_zero_quotients = 0, 0
    require(len(steps) == 4, 'missing or extra long division columns')
    for index, (place, step) in enumerate(zip(reversed(INTEGER_PLACES), steps), 1):
        current, divisor, digit, left, factor, multiplier, difference, remainder = numbers(
            rf'{place}：({NUM})÷({NUM})商([0-9])，({NUM})-({NUM})×([0-9])=({NUM})，余({NUM})', step)
        visible_prefix = int(str(a)[:index])
        require(current == visible_prefix - 10 * b * quotient_prefix, 'dividend does not bind to previous remainder and next digit')
        require((divisor, left, factor, multiplier) == (b, current, b, digit), 'division subtraction operands do not bind')
        require(0 <= remainder < b and difference == remainder == left - factor * multiplier, 'division remainder is wrong')
        nonzero_remainders += bool(remainder)
        interior_zero_quotients += not digit and quotient_prefix != 0
        quotient_prefix = 10 * quotient_prefix + digit
    require(remainder == 0 and quotient_prefix * b == a, 'long division does not finish exactly')
    return {'nonzero_remainders': nonzero_remainders, 'interior_zero_quotients': interior_zero_quotients}


def verify_fractions(steps, a, b):
    require(len(steps) == 3, 'missing or extra fraction steps')
    common, = numbers(rf'用({NUM})作公分母', steps[0])
    match = re.fullmatch(rf'通分：({FRAC})=({FRAC})，({FRAC})=({FRAC})', steps[1])
    require(match is not None and common > 0, 'missing or invalid common-denominator step')
    x, x_common, y, y_common = match.groups()
    first, first_denominator = map(int, x_common.split('/'))
    second, second_denominator = map(int, y_common.split('/'))
    require((x, y) == (a, b) and first_denominator == second_denominator == common, 'unbound fraction or denominator')
    require(Fraction(x_common) == Fraction(a) and Fraction(y_common) == Fraction(b), 'wrong equivalent fraction')
    match = re.fullmatch(rf'分子相加：({NUM})\+({NUM})=({NUM})，得到({FRAC})，化简得({FRAC}|{NUM})', steps[2])
    require(match is not None, 'missing fraction sum or reduction')
    left, right, total = map(int, match.groups()[:3])
    require((left, right, total) == (first, second, first + second), 'wrong numerator addition')
    require(match[4] == f'{total}/{common}' and match[5] == str(Fraction(total, common)), 'wrong fraction reduction')


def verify_linear(steps, a, b):
    require(len(steps) == 2, 'missing or extra equation steps')
    removed, total, subtract, result = numbers(rf'等式两边同时减去({NUM})，x=({NUM})-({NUM})=({NUM})', steps[0])
    x, add, checked = numbers(rf'验算：({NUM})\+({NUM})=({NUM})', steps[1])
    require((removed, total, subtract) == (a, b, a) and result == b - a, 'wrong inverse operation')
    require((x, add, checked) == (result, a, b) and x + add == checked, 'wrong substitution check')


def take_intro(steps, intro):
    require(steps and steps[0] == intro, 'missing calculation setup')
    return steps[1:]


def verify_solution(family, a_text, b_text, response):
    body, separator, final = response.rpartition('；答案：')
    require(separator and '答案：' not in body and final.endswith('。'), 'missing or repeated terminal answer')
    final = final[:-1]
    steps = body.split('；')
    counts = Counter()
    if family == 'fraction-add':
        require(all(0 < Fraction(text) < 1 and str(Fraction(text)) == text for text in (a_text, b_text)), 'inputs are not proper simplest fractions')
        verify_fractions(steps, a_text, b_text)
        left, right = Fraction(a_text), Fraction(b_text)
        result = left + right
        counts['fraction_sum_to_one'] = (result > 1) - (result < 1)
        counts['same_denominator'] = int(left.denominator == right.denominator)
        expected = str(result)
    elif family == 'decimal-add':
        scaled = [Fraction(text) * 1000 for text in (a_text, b_text)]
        a, b = [value.numerator for value in scaled]
        steps = take_intro(steps, '小数点对齐，从千分位开始相加')
        counts['carry_columns'] = verify_add(steps, a, b, DECIMAL_PLACES[:max(len(a_text), len(b_text)) - 1])
        integral, thousandths = divmod(a + b, 1000)
        expected = f'{integral}.{thousandths:03}'
    else:
        a, b = int(a_text), int(b_text)
        width = len(str(a))
        require((str(a), str(b)) == (a_text, b_text), 'non-canonical integer operand')
        if family in ('integer-add', 'integer-sub'):
            require(width in (2, 3, 4) and width == len(str(b)), 'unsupported integer add/subtract width')
            if family == 'integer-add':
                steps = take_intro(steps, '从个位开始相加')
                counts['carry_columns'] = verify_add(steps, a, b, INTEGER_PLACES[:width])
                expected = str(a + b)
            else:
                steps = take_intro(steps, '从个位开始，向左边借1当10，被右边借过就先减1')
                counts['borrow_columns'] = verify_subtraction(steps, a, b, INTEGER_PLACES[:width])
                expected = str(a - b)
        elif family in ('integer-mul', 'rectangle-area'):
            if family == 'rectangle-area':
                require(width == len(str(b)) == 4 and a >= b, 'rectangle dimensions must both have four digits and length >= width')
                steps = take_intro(steps, '面积等于长乘宽')
            else:
                require(width in (2, 3, 4) and 2 <= b <= 99, 'unsupported multiplication width')
            counts.update(verify_products(steps, a, b))
            expected = str(a * b) + ('平方厘米' if family == 'rectangle-area' else '')
        elif family == 'integer-div':
            require(width == 4 and 2 <= b <= 9 and a % b == 0, 'unsupported exact long division operands')
            steps = take_intro(steps, '从左边开始除，每次把余数和下一位合起来')
            counts.update(verify_division(steps, a, b))
            expected = str(a // b)
        else:
            require(100 <= a <= 999 and 1000 <= b <= 9999, 'unsupported equation operands')
            verify_linear(steps, a, b)
            expected = str(b - a)
    require(final == expected, 'wrong final answer, precision, simplification, or units')
    start = len(body) + len(separator)
    return expected, {'message_index': 1, 'start': start, 'end': start + len(expected)}, counts


def checked_row(row):
    require(row.get('schema') == 'tinygpt-course-row-v1', 'wrong row schema')
    messages = row.get('messages', [])
    require(len(messages) == 2 and [msg.get('role') for msg in messages] == ['user', 'assistant'], 'invalid roles')
    question, response = [msg.get('content') for msg in messages]
    for content in (question, response):
        require(isinstance(content, str) and content and not any(tag in content for tag in TAGS + ('\r', '\n')), 'invalid actual text')
    family, a, b, mode = parse_question(question)
    expected, span, counts = verify_solution(family, a, b, response)
    key = primitive(family, a, b)
    metadata = row.get('metadata', {})
    parameters = {'a': a, 'b': b} if family in ('decimal-add', 'fraction-add') else {'a': int(a), 'b': int(b)}
    supplied = metadata.get('parameters')
    require(isinstance(supplied, dict) and supplied == parameters and all(type(supplied[k]) is type(v) for k, v in parameters.items()), 'parameter metadata does not match actual question')
    require(row.get('subject') == 'math' and row.get('category') == family and metadata.get('offline_family') == family, 'subject or category does not match actual question')
    require(metadata.get('learning_kind') == 'rule' and metadata.get('view') == mode, 'learning kind or view metadata disagrees')
    require(type(metadata.get('level')) is int and metadata['level'] == visible_level(family, a, b), 'difficulty does not match actual question')
    require(metadata.get('cohort') == visible_cohort(family, a), 'cohort does not match actual operand width')
    require(metadata.get('critical_values') == (['平方厘米'] if family == 'rectangle-area' else []), 'critical-value metadata does not bind to actual target')
    require(metadata.get('equation_family_id') == encode_equation(equation_key(key)), 'equation metadata does not match actual question')
    require(row.get('source_origin_class') == 'new' and metadata.get('synthetic') is True and metadata.get('teacher_generated') is False, 'source provenance is not procedural')
    require(row.get('answer_spans') == [span], 'answer span does not bind to terminal answer')
    require(row.get('format') == 'trace' and row.get('capability') == ('math' if mode == 'natural' else 'cot'), 'bad view metadata')
    return key, mode, expected, (a, b), counts


def validate(row):
    """Return the canonical primitive and derived answer from the actual text."""
    key, _, expected, _, _ = checked_row(row)
    return key, expected


def joint_profile(operands, measures):
    return '/'.join([f'{len(operands[0])}x{len(operands[1])}', *(f'{key}={measures[key]}' for key in sorted(measures))])


def profile_tv(left, right):
    left_total, right_total = sum(left.values()), sum(right.values())
    require(left_total > 0 and right_total > 0, 'empty matched profile')
    return float(sum(abs(Fraction(left.get(key, 0), left_total) - Fraction(right.get(key, 0), right_total))
                     for key in set(left) | set(right)) / 2)


def check_matched_profiles(profiles):
    distributions = {split: profile_tv(profiles['train'], profiles[split]) for split in ('dev', 'sealed')}
    require(max(distributions.values()) <= 0.05, 'common domain joint profile TV exceeds 0.05')
    return {'passed': True, 'TV': distributions}


def validate_partition(partitions, vocabulary=None, exclusions=None, history=None, enforce_matching=False, reservations=None):
    if vocabulary is not None:
        vocab = json.loads(Path(vocabulary).read_text(encoding='utf-8'))
        require(isinstance(vocab, str) and len(vocab) == len(set(vocab)), 'expected a unique-rune vocabulary string')
        vocab = set(vocab)
    facts, equations = {}, {}
    ids, questions, texts, responses = set(), set(), set(), set()
    by_family = defaultdict(Counter)
    by_split = {}
    width_profiles = defaultdict(Counter)
    column_profiles = defaultdict(Counter)
    levels = defaultdict(Counter)
    cohort_profiles = defaultdict(lambda: defaultdict(lambda: defaultdict(Counter)))
    cohort_counts = defaultdict(lambda: defaultdict(lambda: defaultdict(Counter)))
    exposure_counts = defaultdict(lambda: defaultdict(Counter))
    text_length = Counter()
    oov = Counter()
    for split, rows in partitions.items():
        require(split in PARTITIONS, 'unknown partition file')
        split_facts = Counter()
        row_count = 0
        for row in rows:
            row_count += 1
            try:
                key, mode, expected, operands, columns = checked_row(row)
                require(key not in facts or facts[key][0] == split, 'primitive appears cross-split')
                equation = equation_key(key)
                require(equation not in equations or equations[equation] == key, 'equation family is repeated by a different literal primitive')
                equations[equation] = key
                if reservations is not None:
                    require(reservations.permits(equation, split), 'ancestor candidate reservation disallows this equation in the requested partition')
                    require(row['metadata'].get('ancestor_candidate_partitions') == reservations.locations(equation),
                            'ancestor candidate partition metadata disagrees')
                if exclusions is not None:
                    require(key not in exclusions[split], 'primitive overlaps an excluded prior source')
                if history is not None:
                    require(equation not in history.panel_equations and key not in history.panel_literals, 'primitive or equation overlaps the prior panel')
                    if split != 'train':
                        require(equation not in history.prior_equations, 'primitive overlaps a prior training equation')
                        require(key not in history.prior_literals, 'primitive overlaps a prior training literal')
                    require(row['metadata'].get('prior_source_rows') == history.exposure(key), 'prior source row exposure disagrees')
                fact_id = expected_fact_id(key)
                require(row.get('source_document_id') == row.get('fact_id') == fact_id, 'parent/fact ID does not bind to actual primitive')
                require(row.get('id') == f'{fact_id}:{mode}' and row['id'] not in ids, 'duplicate or malformed row ID')
                require(row.get('split') == PARTITIONS[split] and row.get('answer') == expected, 'partition or answer metadata disagreement')
                require(row.get('training_ready') is False and row.get('deployment') is False, 'source must stay pending')
                family = key[0]
                metadata = row.get('metadata', {})
                level = metadata.get('level')
                cohort = metadata['cohort']
                require(not enforce_matching or cohort != 'fit_cohort' or split == 'train', 'fit cohort is train-only')
                require(metadata.get('view') == mode and metadata.get('offline_family') == family and level in (1, 2, 3), 'missing view, family, or difficulty metadata')
                cohort_counts[family][split][cohort][row['capability']] += 1
                question, response = [msg['content'] for msg in row['messages']]
                require(question not in questions and (question, response) not in texts, 'duplicate actual question or QA text')
                ids.add(row['id'])
                questions.add(question)
                texts.add((question, response))
                responses.add(response)
                text_length['max_question'] = max(text_length['max_question'], len(question))
                text_length['max_response'] = max(text_length['max_response'], len(response))
                text_length['max_combined'] = max(text_length['max_combined'], len(question) + len(response))
                text_length['total_question'] += len(question)
                text_length['total_response'] += len(response)
                if vocabulary is not None:
                    oov.update(character for character in question + response if character not in vocab)
                views = facts.setdefault(key, (split, set()))[1]
                require(mode not in views, 'duplicate view of a primitive')
                views.add(mode)
                if mode == 'natural':
                    by_family[family][split] += 1
                    split_facts[family] += 1
                    width_profiles[family]['x'.join(str(len(operand)) for operand in operands)] += 1
                    for label, value in columns.items():
                        column_profiles[family][f'{label}:{value}'] += 1
                    levels[family][str(level)] += 1
                    profile = joint_profile(operands, columns)
                    cohort_profiles[family][split][cohort][profile] += 1
                    if history is not None:
                        prior_counts = exposure_counts[family][split]
                        prior_counts['literal_seen_facts'] += key in history.prior_literals
                        prior_counts['equation_seen_facts'] += equation in history.prior_equations
                        if enforce_matching and cohort == 'fit_cohort':
                            require(split == 'train' and equation in history.prior_equations, 'fit cohort must be historically observed and train-only')
            except ValueError as exc:
                raise ValueError(f'{split} line {row_count}: {exc}') from exc
        by_split[split] = {'rows': row_count, 'unique_facts': sum(split_facts.values())}
    require(all(views == {'natural', 'proof'} for _, views in facts.values()), 'each primitive needs one natural and one proof view')
    matching = {}
    if enforce_matching:
        for family, splits in cohort_profiles.items():
            common = {split: counts['common_domain'] for split, counts in splits.items()}
            metrics = check_matched_profiles(common)
            mixed = common['train'] + splits['train'].get('fit_cohort', Counter())
            metrics['full_mixed_train_to_novel_TV'] = {split: profile_tv(mixed, common[split]) for split in ('dev', 'sealed')}
            matching[family] = metrics
    return {
        'rows': len(texts), 'unique_facts': len(facts), 'unique_questions': len(questions), 'unique_qa_texts': len(texts),
        'unique_responses': len(responses), 'views_per_fact': 2, 'by_split': by_split,
        'unique_facts_by_family_and_split': dict(by_family), 'literal_width_profiles_by_family': dict(width_profiles),
        'carry_and_borrow_profiles_by_family': dict(column_profiles), 'levels_by_family': dict(levels),
        'text_characters': dict(text_length), 'task_markers': {tag: 0 for tag in TAGS},
        'oov_character_counts': dict(oov), 'invalid_rows': 0, 'cross_split_primitive_overlap': 0,
        'distinct_equation_families': len(equations), 'cross_split_equation_overlap': 0,
        'ancestor_to_current_partition_overlap': reservations.current_overlaps(facts) if reservations is not None else {},
        'cohort_joint_profiles': {family: {split: dict(cohorts) for split, cohorts in splits.items()}
                                  for family, splits in cohort_profiles.items()},
        'cohort_counts': {family: {split: {cohort: {'math_rows': counts['math'], 'cot_rows': counts['cot'],
                                                    'facts': counts['math'], 'qa_rows': sum(counts.values())}
                                          for cohort, counts in cohorts.items()} for split, cohorts in splits.items()}
                          for family, splits in cohort_counts.items()},
        'history_overlap_by_family_and_split': {family: dict(splits) for family, splits in exposure_counts.items()},
        'joint_profile_alignment': matching,
    }


def validate_corpus(directory, vocabulary=None, verify_exclusions=False):
    directory = Path(directory)
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    require(manifest.get('version') == SOURCE_VERSION, 'validator requires a v3 manifest')
    require(set(manifest['files']) == {f'{split}.jsonl' for split in PARTITIONS}, 'unexpected split files')
    for name, digest in manifest['source_code_sha256'].items():
        require(hashlib.sha256((directory / manifest['source_snapshot'] / name).read_bytes()).hexdigest() == digest,
                f'{name} source snapshot SHA256 mismatch')
    if vocabulary is not None:
        require(hashlib.sha256(Path(vocabulary).read_bytes()).hexdigest() == manifest['vocabulary_sha256'], 'vocabulary SHA256 mismatch')
    partitions = {}
    for split in PARTITIONS:
        path = directory / f'{split}.jsonl'
        expected = manifest['files'][path.name]
        require(hashlib.sha256(path.read_bytes()).hexdigest() == expected['sha256'], f'{path.name} SHA256 mismatch')
        with path.open(encoding='utf-8') as stream:
            rows = [json.loads(line) for line in stream]
        require(len(rows) == expected['rows'], 'row count mismatch')
        partitions[split] = rows
    expected = manifest['prior_source_exclusions']['sources']
    history = None
    if verify_exclusions or not expected:
        history = read_history((record['scope'], record['path']) for record in expected)
        require(expected == history.records, 'prior source SHA256 or extraction inventory mismatch')
    recorded_reservations = manifest['ancestor_candidate_reservations']
    reservations = read_candidate_reservations(record['directory'] for record in recorded_reservations['versions'])
    require(reservations.records == recorded_reservations['versions'], 'ancestor candidate SHA256 or extraction inventory mismatch')
    require(sum(len(splits) > 1 for splits in reservations.assigned.values()) == recorded_reservations['conflict_equations'],
            'ancestor conflict equation count mismatch')
    require(len(reservations.assigned) == recorded_reservations['reserved_equations'], 'ancestor reservation total mismatch')
    require(reservations.ancestor_overlaps() == recorded_reservations['ancestor_overlaps'], 'ancestor overlap matrix mismatch')
    inventory = validate_partition(partitions, vocabulary=vocabulary, history=history, enforce_matching=True, reservations=reservations)
    for key, value in inventory.items():
        if key == 'history_overlap_by_family_and_split' and history is None:
            continue
        require(value == manifest.get(key), f'manifest inventory mismatch for {key}')
    require(set(inventory['unique_facts_by_family_and_split']) == QUESTIONS.keys(), 'incorrect family set')
    for family_counts in inventory['unique_facts_by_family_and_split'].values():
        require(family_counts == manifest['facts_per_family_by_split'], 'incorrect fact count by family or split')
    for family, plan in manifest['planned_distribution'].items():
        actual = inventory['cohort_joint_profiles'][family]
        for split, profile_counts in plan['common_domain_joint_facts'].items():
            require(actual[split]['common_domain'] == profile_counts, f'{family} planned width/procedure quotas disagree')
        require(sum(actual['train'].get('fit_cohort', {}).values()) == plan['fit_cohort_train_facts'],
                f'{family} planned fit count disagrees')
    return inventory


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=Path('data/elementary-core-coverage-v3/math'))
    parser.add_argument('--vocabulary', type=Path, default=Path('out/elementary-training-prep-20261204-v1/reference/vocabulary.json'))
    parser.add_argument('--verify-exclusions', action='store_true', help='Read/hash the exact prior inputs and independently repeat the overlap check.')
    args = parser.parse_args()
    print(json.dumps(validate_corpus(args.data, args.vocabulary, args.verify_exclusions), ensure_ascii=False, indent=2))
