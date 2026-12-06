"""Generate supplementary elementary context worlds offline."""
import argparse
from collections import Counter
import hashlib
from itertools import product
import json
from pathlib import Path
import random
import re
import string

from validate_elementary_core_context import checked_name, collect_partitions, validate


SEED = 20261205
VERSION = 'elementary-context-v2'
FAMILIES = ('location', 'tracking', 'state', 'copy')
MODES = {'location': ('direct', 'proof'), 'tracking': ('direct', 'proof'),
         'state': ('dialogue',), 'copy': ('dialogue',)}
PLACES = ('教室', '书房', '花园', '厨房', '卧室', '客厅', '操场', '公园',
          '图书馆', '食堂', '门口', '走廊')
OBJECTS = ('白球', '灰球', '苹果', '积木', '杯子', '香蕉', '铅笔', '书包', '水壶', '雨伞')
SHARED_PREFIXES = '陈刘王赵杨周吴郑孙何许李张徐黄高罗谢唐沈陆程方'
PREFIXES = {'train': SHARED_PREFIXES + '林', 'dev': SHARED_PREFIXES + '苏叶欧季',
            'sealed': SHARED_PREFIXES + '孟秦贺蓝'}
GIVEN = {'train': '明安平文青志乐宇山海松竹兰梅雪风春红江东',
         'dev': '清宁晓星林可', 'sealed': '月云思佳雨禾'}


def names(rng, split, count, name_pool):
    if name_pool is not None and split in name_pool:
        return rng.sample(name_pool[split], count)
    result = []
    while len(result) < count:
        prefix = rng.choice(PREFIXES[split])
        suffix = ''.join(rng.choices(GIVEN[split], k=rng.randint(1 if split == 'train' else 2, 3)))
        name = prefix + suffix
        if name not in result:
            result.append(name)
    return result


def location(rng, split, index, mode, name_pool):
    answer = ('是', '否', '无法确定')[index % 3]
    variant = index // 3
    people = names(rng, split, rng.randint(3, 6), name_pool)
    who = people[0]
    place, other, third = rng.sample(PLACES, 3)
    used_places = {place}
    if answer == '是':
        relevant = [f'{who}在{place}']
        category = 'positive'
    elif answer == '否':
        relevant, category = (
            ([f'{who}不在{place}'], 'excluded'),
            ([f'{who}在{other}'], 'different_place'),
            ([f'{who}在{other}或{third}'], 'outside_options'),
        )[variant % 3]
        if category in ('different_place', 'outside_options'):
            used_places.add(other)
        if category == 'outside_options':
            used_places.add(third)
    else:
        alternatives = (place, other) if variant // 3 % 2 == 0 else (other, place)
        relevant, category = (
            ([f'{who}在{alternatives[0]}或{alternatives[1]}'], 'possible_option'),
            ([f'{who}不在{other}'], 'other_place_excluded'),
            ([], 'person_unmentioned'),
        )[variant % 3]
        if category != 'person_unmentioned':
            used_places.add(other)
    if relevant and rng.randrange(2):
        safe = rng.choice([p for p in PLACES if p not in (place, other, third)])
        relevant.append(f'{who}不在{safe}')
        used_places.add(safe)
    facts = list(relevant)
    for person in people[1:]:
        first, second = rng.sample(PLACES, 2)
        style = rng.randrange(3)
        facts.append((f'{person}在{first}', f'{person}不在{first}', f'{person}在{first}或{second}')[style])
        used_places.add(first)
        if style == 2:
            used_places.add(second)
    rng.shuffle(facts)
    query = rng.choice((f'{who}在{place}吗？', f'按记录，{who}在{place}吗？', f'请问，{who}在不在{place}？'))
    header = rng.choice(('每个人只能在一个地方。', '每个人都只在一个地方。'))
    question = header + '。'.join(facts) + '。' + query
    question += '请说明依据，再给答案。' if mode == 'proof' else '只回答是、否或无法确定。'
    if mode == 'proof':
        support = '；'.join(fact for fact in facts if fact in relevant)
        if not support:
            support = f'记录没有提到{who}'
        reply = f'依据：{support}；答案：{answer}。'
    else:
        reply = answer
    return [(question, reply, answer)], people, category, len(facts), used_places


def tracking(rng, split, index, mode, name_pool):
    size = rng.randint(2, 4)
    people = names(rng, split, size, name_pool)
    objects = rng.sample(OBJECTS, size)
    start_places = rng.sample(PLACES, size)
    used_places = set(start_places)
    initial = []
    paths = []
    support = {}
    final_places = {}
    query_object = rng.choice(objects)
    for person, obj, start in zip(people, objects, start_places):
        initial.append(rng.choice((f'起初，{person}在{start}', f'{person}一开始在{start}')))
        object_start = rng.choice((f'起初，{obj}在{start}', f'{obj}一开始在{start}'))
        initial.append(object_start)
        first, second, third = rng.sample([p for p in PLACES if p != start], 3)
        used_places.update((first, second))
        events = [
            rng.choice((f'{person}拿起{obj}', f'{person}把{obj}拿起来')),
            rng.choice((f'{person}走到{first}', f'{person}去了{first}')),
        ]
        released = index % 2 == 0 if obj == query_object else rng.randrange(2) == 0
        if released:
            events.append(rng.choice((f'{person}放下{obj}', f'{person}把{obj}放下了')))
        events.append(rng.choice((f'{person}走到{second}', f'{person}去了{second}')))
        if rng.randrange(2):
            events.append(rng.choice((f'{person}走到{third}', f'{person}去了{third}')))
            used_places.add(third)
        support[obj] = [object_start, *(events[:3] if released else events)]
        final_places[obj] = first if released else (third if len(events) == 4 else second)
        paths.append(events)
    rng.shuffle(initial)
    chronology = []
    while paths:
        lane = rng.randrange(len(paths))
        chronology.append(paths[lane].pop(0))
        if not paths[lane]:
            paths.pop(lane)
    if index % 5 == 0:
        query_object = rng.choice([obj for obj in OBJECTS if obj not in objects])
    answer = final_places.get(query_object, '无法确定')
    relevant = support.get(query_object)
    category = ('unrecorded_object' if relevant is None
                else 'released' if any('放下' in event for event in relevant) else 'held')
    question = '。'.join(initial + chronology) + '。'
    question += rng.choice((f'{query_object}现在在哪里？', f'现在{query_object}在哪儿？', f'最后{query_object}在哪个地方？'))
    question += '请说明依据，再给答案。' if mode == 'proof' else '只回答地点或无法确定。'
    if mode == 'proof':
        evidence = '；'.join(relevant) if relevant else f'记录没有提到{query_object}'
        reply = f'依据：{evidence}；答案：{answer}。'
    else:
        reply = answer
    return [(question, reply, answer)], people, category, len(initial) + len(chronology), {
        *used_places, *objects, query_object,
    }


STATE = {
    'name': (('我叫{}', '我的名字是{}'),
             ('我叫什么名字？', '你还记得我的名字吗？'),
             '更正前我叫什么名字？', '你叫{}。', '你之前说你叫{}。'),
    'pet': (('我的小狗叫{}', '我家小狗的名字是{}'),
            ('我的小狗叫什么名字？', '我说的那只小狗，它叫什么？'),
            '更正前我的小狗叫什么？', '你的小狗叫{}。', '你之前说你的小狗叫{}。'),
    'identifier': (('我的编号是{}', '请记下我的编号{}'),
                   ('我的编号现在是多少？', '你还记得我的编号吗？'),
                   '更正前我的编号是多少？', '你的编号是{}。', '你之前报的编号是{}。'),
    'place': (('我现在在{}', '我现在的位置是{}'),
              ('我现在在哪儿？', '你还记得我在哪个地方吗？'),
              '更正前我在哪里？', '你在{}。', '你之前说你在{}。'),
}


def identifier(rng, split, leading=False, mixed=False, length=None):
    bucket = {'train': range(8), 'dev': range(8, 9), 'sealed': range(9, 10)}[split]
    length = length if length is not None else rng.randint(3, 9)
    while True:
        first = '0' if leading else rng.choice(string.digits[1:] + (string.ascii_uppercase if mixed else ''))
        tail = rng.choices(string.digits + (string.ascii_letters if mixed else ''), k=length - 1)
        value = first + ''.join(tail)
        if mixed and not (any(c.isalpha() for c in value) and any(c.isdigit() for c in value)):
            continue
        if hashlib.sha256(value.encode('ascii')).digest()[0] % 10 in bucket:
            return value


def state(rng, split, index, mode, name_pool):
    people = names(rng, split, 4, name_pool)
    slots = list(STATE)
    focus = slots[index % len(slots)]
    changed_round = index // 4
    changes = changed_round % 4 != 0
    unknown = not changes and changed_round % 8 == 0
    remaining = [slot for slot in slots if slot != focus]
    if unknown:
        distractors = remaining
    elif focus == 'identifier':
        distractors = rng.sample(remaining, rng.randint(1, 2))
    else:
        distractors = ['identifier', *rng.sample([slot for slot in remaining if slot != 'identifier'], rng.randrange(2))]
    first_id = identifier(rng, split, leading=index % 3 == 0)
    second_id = first_id
    while second_id == first_id:
        second_id = identifier(rng, split, leading=index % 3 != 0)
    values = dict(zip(slots, (people[0], people[1], first_id, rng.choice(PLACES))))
    new_value = {'name': people[2], 'pet': people[3], 'identifier': second_id,
                 'place': rng.choice([p for p in PLACES if p != values['place']])}[focus]
    initial = list(distractors) if unknown else [focus, *distractors]
    rng.shuffle(initial)
    present = set(initial)
    declarations = [rng.choice(STATE[slot][0]).format(values[slot]) for slot in initial]
    used_names = [values[slot] for slot in initial if slot in ('name', 'pet')]
    used_values = {values[slot] for slot in initial}
    turns = [('。'.join(declarations) + '。', '好，我记下了。', None)]
    if changed_round % 3 == 0:
        distractor = rng.choice(distractors)
        turns.append((rng.choice(STATE[distractor][1]), STATE[distractor][3].format(values[distractor]), values[distractor]))
    if changes:
        correction = rng.choice(('更正一下，', '刚才说错了，'))
        turns.append((correction + rng.choice(STATE[focus][0]).format(new_value) + '。', '好，按你说的更新了。', None))
        used_values.add(new_value)
        if focus in ('name', 'pet'):
            used_names.append(new_value)
    _, questions, earlier_question, current_reply, earlier_reply = STATE[focus]
    current_value = new_value if changes else values[focus]
    current = ((rng.choice(questions), current_reply.format(current_value), current_value) if focus in present
               else (questions[0], '我还不知道。', '无法确定'))
    earlier = ((earlier_question, earlier_reply.format(values[focus]), values[focus]) if changes
               else (earlier_question, '记录里没有更正前的信息。', '无法确定'))
    checks = [current, earlier]
    rng.shuffle(checks)
    turns.extend(checks)
    if changed_round % 3 == 1:
        distractor = rng.choice(distractors)
        turns.append((rng.choice(STATE[distractor][1]), STATE[distractor][3].format(values[distractor]), values[distractor]))
    status = 'updated' if changes else 'unchanged' if focus in present else 'unknown'
    return turns, used_names, f'{focus}_{status}', len(turns), used_values


COPY_FORMS = (
    ('登记表上的姓名是{}', '草稿上的姓名是{}',
     ('请原样写出登记表上的姓名。', '只抄登记表上的姓名。'),
     ('请原样写出草稿上的姓名。', '只抄草稿上的姓名。'), 'name'),
    ('屏幕上显示的是{}', '纸条上记的是{}',
     ('请把屏幕上的内容原样抄下来。', '原样抄写屏幕上的内容。'),
     ('请照抄纸条上的内容。', '请原样写出纸条上的内容。'), 'mixed'),
    ('借书卡上的编号是{}', '旧卡上的编号是{}',
     ('请原样抄下借书卡上的编号。', '请只写出借书卡上的编号。'),
     ('请原样抄下旧卡上的编号。', '请只写出旧卡上的编号。'), 'numeric'),
    ('计时器显示的结果是{}', '我猜的结果是{}',
     ('请原样写出计时器显示的结果。', '只抄计时器上的结果。'),
     ('请原样写出我猜的结果。', '只写我猜的结果。'), 'result'),
    ('盒子上的编号是{}', '袋子上的编号是{}',
     ('请原样抄下盒子上的编号。', '只写盒子上的编号。'),
     ('请原样抄下袋子上的编号。', '只写袋子上的编号。'), 'numeric'),
)


def copy_text(rng, split, index, mode, name_pool):
    form = index % len(COPY_FORMS)
    primary, secondary, primary_queries, secondary_queries, category = COPY_FORMS[form]
    profile, cell = divmod(index // len(COPY_FORMS), 8)
    field = cell & 1
    # A complete block crosses both selected fields, display orders and turn layouts.
    # The feature pair is fixed throughout the block and assigned before the query.
    if category == 'name':
        values = names(rng, split, 2, name_pool)
        mentioned = values
    else:
        widths_and_zero = (
            ((3, True), (4, False)),
            ((5, False), (5, False)),
            ((6, False), (7, True)),
            ((8, True), (6, True)),
            ((9, False), (9, True)),
        )[(profile + form) % 5]
        values = []
        for width, zero in widths_and_zero:
            value = identifier(rng, split, leading=zero, mixed=category == 'mixed', length=width)
            while value in values:
                value = identifier(rng, split, leading=zero, mixed=category == 'mixed', length=width)
            values.append(value)
        mentioned = []
    answer = values[field]
    prompts = (primary_queries, secondary_queries)[field]
    claims = [primary.format(values[0]), secondary.format(values[1])]
    if cell & 2:
        claims.reverse()
    context = '，'.join(claims) + '。'
    query = rng.choice(prompts)
    if cell & 4:
        turns = [(context, '好，我记下了。', None), (query, answer, answer)]
    else:
        turns = [(context + query, answer, answer)]
    return turns, mentioned, category, len(turns), set(values)


def build_row(family, index, split, mode, *, name_pool=None):
    """Build one source view of a deterministic world."""
    if split not in PREFIXES or family not in MODES or mode not in MODES[family] or index < 0:
        raise ValueError((family, index, split, mode))
    rng = random.Random(f'{SEED}:{VERSION}:{split}:{family}:{index}')
    build = {'location': location, 'tracking': tracking, 'state': state, 'copy': copy_text}[family]
    turns, mentioned, subtype, level, values = build(rng, split, index, mode, name_pool)
    parent = f'{VERSION}:{split}:{family}:{index}'
    messages, spans = [], []
    for question, answer, span in turns:
        messages.extend(({'role': 'user', 'content': question}, {'role': 'assistant', 'content': answer}))
        if span and span in answer:
            start = answer.rindex(span)
            spans.append({'message_index': len(messages) - 1, 'start': start, 'end': start + len(span)})
    critical_values = sorted(set(mentioned) | values)
    literal = re.compile('|'.join(re.escape(value) for value in
                                  sorted(critical_values, key=lambda value: (-len(value), value))))
    critical_spans = [
        {'message_index': index, 'start': match.start(), 'end': match.end()}
        for index in range(1, len(messages), 2)
        for match in literal.finditer(messages[index]['content'])
    ]
    capability = {'direct': 'reasoning', 'proof': 'cot'}.get(mode, 'user_state')
    row = {
        'schema': 'tinygpt-course-row-v1', 'id': f'{parent}:{mode}', 'capability': capability,
        'subject': 'reasoning' if mode != 'dialogue' else 'user_state', 'category': family,
        'format': mode, 'messages': messages, 'answer_spans': spans,
        'critical_span_contract': 'literal-slots-v1', 'critical_spans': critical_spans,
        'source_document_id': parent, 'fact_id': parent, 'source_origin_class': 'new',
        'split': split, 'quality_status': 'programmatically-verified-actual-text',
        'metadata': {'entities': sorted(set(mentioned)), 'critical_values': critical_values,
                     'offline_family': family,
                     'subtype': subtype, 'level': level, 'learning_kind': 'context_process',
                     'assistant_supervision': 'all_assistant_turns_and_encoder_stop_tokens',
                     'synthetic': True, 'teacher_generated': False},
        'provenance': {'generator': 'scripts/build_elementary_core_context.py', 'seed': SEED, 'index': index},
        'training_ready': False, 'deployment': False,
    }
    validate(row)
    return row


def build_course(out, train=2000, dev=200, sealed=200, vocabulary=None, name_pool_path=None,
                 historical_evidence=None):
    """Write a new source package after cross-partition verification."""
    out = Path(out)
    if out.exists():
        raise FileExistsError(out)
    counts = {'train': train, 'dev': dev, 'sealed': sealed}
    if any(count < 1 for count in counts.values()):
        raise ValueError('each partition needs at least one world per family')
    if historical_evidence is not None and name_pool_path is None:
        raise ValueError('historical evidence requires a frozen evaluation name pool')
    name_pool = None
    if name_pool_path is not None:
        name_pool_path = Path(name_pool_path)
        name_pool = json.loads(name_pool_path.read_text(encoding='utf-8'))
        if not isinstance(name_pool, dict) or set(name_pool) not in ({'dev', 'sealed'}, set(PREFIXES)):
            raise ValueError('invalid name pool')
        if any(not isinstance(items, list) or len(items) < 6 for items in name_pool.values()):
            raise ValueError('each configured name pool needs at least six names')
        all_names = [checked_name(name) for partition in name_pool.values() for name in partition]
        if len(set(all_names)) != len(all_names):
            raise ValueError('name pool names must be unique and partition disjoint')
    rows = {
        split: [build_row(family, index, split, mode, name_pool=name_pool)
                for family in FAMILIES for index in range(count) for mode in MODES[family]]
        for split, count in counts.items()
    }
    stats = collect_partitions(rows, expected_counts=counts, name_pool=name_pool)
    vocabulary_info = None
    if vocabulary is not None:
        vocabulary = Path(vocabulary)
        allowed = set(json.loads(vocabulary.read_text(encoding='utf-8')))
        missing = set()
        for partition in rows.values():
            for row in partition:
                for message in row['messages']:
                    missing.update(set(message['content']) - allowed)
        if missing:
            raise ValueError(f'characters outside the frozen vocabulary: {sorted(missing)}')
        vocabulary_info = {'path': vocabulary.as_posix(), 'sha256': file_sha(vocabulary),
                           'characters': len(allowed), 'missing': 0}
    out.mkdir(parents=True)
    files = {}
    for split, partition in rows.items():
        path = out / f'{split}.jsonl'
        with path.open('x', encoding='utf-8', newline='\n') as stream:
            for row in partition:
                stream.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
        files[path.name] = {'rows': len(partition), 'sha256': file_sha(path)}
    name_pool_info = None
    if name_pool_path is not None:
        frozen_pool = out / 'name-pool.json'
        frozen_pool.write_bytes(name_pool_path.read_bytes())
        name_pool_info = {'path': frozen_pool.name, 'sha256': file_sha(frozen_pool),
                          'available_names_per_partition': {split: len(items) for split, items in name_pool.items()}}
    history_info = None
    if historical_evidence is not None:
        history = {**historical_evidence, 'selected_name_pool': name_pool_info}
        history_path = out / 'historical-name-exclusion.json'
        history_path.write_text(json.dumps(history, ensure_ascii=False, indent=2) + '\n',
                                encoding='utf-8', newline='\n')
        history_info = {'path': history_path.name, 'sha256': file_sha(history_path)}
    snapshot_dir = out / 'source-snapshot'
    snapshot_dir.mkdir()
    source_shas = {}
    for name in ('build_elementary_core_context.py', 'validate_elementary_core_context.py',
                 'test_elementary_core_context.py', 'course_row_contract.py'):
        snapshot = snapshot_dir / name
        snapshot.write_bytes(Path(__file__).with_name(name).read_bytes())
        source_shas[f'scripts/{name}'] = file_sha(snapshot)
    manifest = {
        'schema': 'elementary-core-context-v2', 'seed': SEED, 'worlds_per_family': counts,
        'partitions': stats, 'files': files, 'training_ready': False, 'deployment': False,
        'source_code_sha256': source_shas,
        'frozen_vocabulary_coverage': vocabulary_info,
        'name_pool': name_pool_info,
        'historical_name_exclusion': history_info,
        'supervision': 'All assistant turns include supervised text and trainer-added newline/EOS. '
                       'answer_spans mark present concrete answers, including prior/current values.',
        'split_policy': 'World and primitive keys come from actual visible evidence. '
                        'Names are full-name disjoint, with shared prefixes and held-out prefixes.',
        'exposure': 'Rows, question/answer turns and unique worlds are separate counts. '
                    'Direct and proof are paired views, and optimization exposure is pending.',
    }
    (out / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n',
                                       encoding='utf-8', newline='\n')
    return manifest


def file_sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def scan_evaluation_name_pool(training_sources):
    """Exclude literal full names found in frozen historical inputs.

    training_sources maps local paths to their audited, pre-scan SHA256 values.
    JSON Unicode escapes and literal Unicode are both searched. The scan is
    intentionally conservative and can also exclude names found in metadata.
    """
    splits = ('dev', 'sealed')
    candidates = {
        split: {prefix + ''.join(suffix) for prefix in PREFIXES[split]
                for length in (2, 3) for suffix in product(GIVEN[split], repeat=length)}
        for split in splits
    }
    by_name = {name: split for split in splits for name in candidates[split]}
    prefixes = ''.join(sorted({name[0] for name in by_name}))
    suffixes = ''.join(sorted({char for name in by_name for char in name[1:]}))
    matches = re.compile(rf'([{prefixes}])(?=([{suffixes}]{{2,3}}))')
    escapes = re.compile(r'\\u([4-9][0-9a-fA-F]{3})')
    omitted = {split: set() for split in splits}
    sources = {}
    for path, expected_sha in training_sources.items():
        path = Path(path)
        actual = hashlib.sha256()
        found = set()
        overlap = b''
        newlines = 0
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
                actual.update(chunk)
                newlines += chunk.count(b'\n')
                text = (overlap + chunk).decode('utf-8', errors='ignore')
                overlap = chunk[-64:]
                if '\\u' in text:
                    text = escapes.sub(lambda match: chr(int(match[1], 16)), text)
                for hit in matches.finditer(text):
                    full = hit[1] + hit[2]
                    if full in by_name:
                        found.add(full)
                    if full[:3] in by_name:
                        found.add(full[:3])
        if actual.hexdigest() != expected_sha:
            raise ValueError(f'historical input differs from pre-scan SHA256: {path}')
        for name in found:
            omitted[by_name[name]].add(name)
        sources[path.as_posix()] = {
            'sha256_before': expected_sha, 'sha256_during_scan': actual.hexdigest(),
            'line_breaks': newlines, 'excluded_candidates': len(found),
        }
    for path, evidence in sources.items():
        after = file_sha(Path(path))
        if after != evidence['sha256_before']:
            raise ValueError(f'historical input changed while scanning: {path}')
        evidence['sha256_after'] = after
    pools, stats = {}, {}
    for split in splits:
        eligible = candidates[split] - omitted[split]
        lengths = {length: sorted(name for name in eligible if len(name) == length) for length in (3, 4)}
        rng = random.Random(f'{SEED}:historical-names:{split}')
        pools[split] = sorted(rng.sample(lengths[3], min(len(lengths[3]), 850))
                              + rng.sample(lengths[4], min(len(lengths[4]), 1050)))
        stats[split] = {
            'enumerated_candidates': len(candidates[split]), 'historical_collisions': len(omitted[split]),
            'eligible': len(eligible), 'frozen_pool_names': len(pools[split]),
            'frozen_lengths': dict(sorted(Counter(str(len(name)) for name in pools[split]).items())),
            'frozen_prefixes': len({name[0] for name in pools[split]}),
            'frozen_names_seen_in_scanned_sources': sum(name in omitted[split] for name in pools[split]),
        }
    return pools, {'seed': SEED, 'sources': sources, 'candidates': stats}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--train-per-family', type=int, default=2000)
    parser.add_argument('--dev-per-family', type=int, default=200)
    parser.add_argument('--sealed-per-family', type=int, default=200)
    parser.add_argument('--vocabulary', type=Path)
    parser.add_argument('--name-pool', type=Path)
    parser.add_argument('--historical-evidence', type=Path)
    args = parser.parse_args()
    history = json.loads(args.historical_evidence.read_text(encoding='utf-8')) if args.historical_evidence else None
    report = build_course(args.out, args.train_per_family, args.dev_per_family,
                          args.sealed_per_family, args.vocabulary, args.name_pool, history)
    print(json.dumps({'files': report['files'], 'worlds_per_family': report['worlds_per_family']},
                     ensure_ascii=False))
