"""Audit contextual source rows from visible text, independently of the builder."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from course_row_contract import checked_messages


NAME = r'[一-龯]{2,4}'
NUMBER = r'[0-9]{3,9}'
CODE = r'[0-9A-Za-z]{3,9}'
OBJECTS = frozenset(('白球', '灰球', '苹果', '积木', '杯子', '香蕉', '铅笔', '书包', '水壶', '雨伞'))
FORBIDDEN_NAMES = tuple(prefix + char * 2 for prefix in '青蓝' for char in '甲乙丙丁戊己')
SOURCE_VERSION = 'elementary-context-v2'


def checked_name(name):
    if not isinstance(name, str) or not re.fullmatch(NAME, name) or name in FORBIDDEN_NAMES:
        raise ValueError('unexpected or reserved person name')
    return name


def sentences(text):
    parts = text.split('。')
    if parts[-1] or not all(parts[:-1]):
        raise ValueError('expected complete sentences')
    return parts[:-1]


def answer_view(question, direct_instruction, mode):
    if mode not in ('direct', 'proof'):
        raise ValueError('expected direct or proof view')
    instruction = '请说明依据，再给答案。' if mode == 'proof' else direct_instruction
    if not question.endswith(instruction):
        raise ValueError('answer instruction and view disagree')
    question = question[:-len(instruction)]
    if not question.endswith('？'):
        raise ValueError('final question missing')
    *facts, query = question.split('。')
    return facts, query


def check_answer(reply, answer, mode, evidences, subject):
    if mode == 'proof':
        support = '；'.join(evidences) if evidences else f'记录没有提到{subject}'
        if reply != f'依据：{support}；答案：{answer}。':
            raise ValueError('proof is incomplete, references the wrong evidence or has an incorrect result')
    elif reply != answer:
        raise ValueError('wrong direct answer or trailing content')
    return span_at(1, len(reply) - len(answer) - 1 if mode == 'proof' else 0, answer)


def span_at(message_index, start, value):
    return {'message_index': message_index, 'start': start, 'end': start + len(value)}


def check_location(question, reply, mode):
    clauses, query = answer_view(question, '只回答是、否或无法确定。', mode)
    if not clauses or clauses[0] not in ('每个人只能在一个地方', '每个人都只在一个地方'):
        raise ValueError('missing exclusivity rule')
    facts = clauses[1:]
    query_match = re.fullmatch(rf'(?:按记录，|请问，)?({NAME}?)(?:在不在|在)([一-龯]{{2,4}}?)(?:吗)?？', query)
    if not query_match:
        raise ValueError('unrecognized location question')
    who, place = query_match.groups()
    names = {checked_name(who)}
    values = {place}
    predicates, options, exclusions = [], {}, {}
    relevant = []
    alternative_position = None
    for clause in facts:
        match = re.fullmatch(rf'({NAME}?)(不在|在)([一-龯]{{2,4}}?)(?:或([一-龯]{{2,4}}))?', clause)
        if not match:
            raise ValueError('unrecognized location evidence')
        person, operation, first, second = match.groups()
        names.add(checked_name(person))
        values.add(first)
        if second:
            values.add(second)
        if person == who:
            relevant.append(clause)
            if second and place in (first, second):
                alternative_position = (first, second).index(place)
        if operation == '不在':
            if second:
                raise ValueError('negation of several places is outside this source grammar')
            exclusions.setdefault(person, set()).add(first)
        else:
            choices = {first, second} if second else {first}
            if second == first:
                raise ValueError('repetition is not an alternative location')
            options[person] = options.get(person, choices) & choices
        predicates.append((person, operation, tuple(sorted((first, second))) if second else (first,)))
    if len(set(predicates)) != len(predicates):
        raise ValueError('duplicate location premise')
    for person in options:
        options[person] -= exclusions.get(person, set())
        if not options[person]:
            raise ValueError('contradictory location record')
    if place in exclusions.get(who, set()) or (who in options and place not in options[who]):
        answer = '否'
        subtype = 'excluded' if place in exclusions.get(who, set()) else (
            'different_place' if len(options[who]) == 1 else 'outside_options')
    elif options.get(who) == {place}:
        answer = '是'
        subtype = 'positive'
    else:
        answer = '无法确定'
        subtype = ('possible_option' if who in options else
                   'other_place_excluded' if who in exclusions else 'person_unmentioned')
    span = check_answer(reply, answer, mode, relevant, who)
    return (answer, names, tuple(sorted(predicates)), (who, place), len(facts), subtype,
            [], values, [span], {'alternative_position': alternative_position if subtype == 'possible_option' else None})


def check_tracking(question, reply, mode):
    facts, query = answer_view(question, '只回答地点或无法确定。', mode)
    asked = re.fullmatch(r'([一-龯]{2,4})现在在哪里？|(?:现在|最后)([一-龯]{2,4})(?:在哪儿|在哪个地方)？', query)
    if not asked:
        raise ValueError('unrecognized tracking question')
    target = next(group for group in asked.groups() if group is not None)
    if target not in OBJECTS:
        raise ValueError('tracking question must name an object')
    values = {target}
    positions, held, traces = {}, {}, {}
    events, initial = [], []
    names = set()
    for fact in facts:
        start = re.fullmatch(r'(?:起初，([一-龯]{2,4}?)在|([一-龯]{2,4}?)一开始在)([一-龯]{2,4})', fact)
        if start:
            a, b, place = start.groups()
            entity = a or b
            if entity in positions or events:
                raise ValueError('initial positions must be unique and precede the timeline')
            positions[entity] = place
            values.add(place)
            initial.append((entity, place))
            if entity in OBJECTS:
                traces[entity] = [fact]
                values.add(entity)
            else:
                names.add(checked_name(entity))
            continue
        move = re.fullmatch(rf'({NAME}?)(?:走到|去了)([一-龯]{{2,4}})', fact)
        pickup = re.fullmatch(rf'({NAME}?)(?:拿起([一-龯]{{2,4}})|把([一-龯]{{2,4}})拿起来)', fact)
        drop = re.fullmatch(rf'({NAME}?)(?:放下([一-龯]{{2,4}})|把([一-龯]{{2,4}})放下了)', fact)
        action = move or pickup or drop
        if not action:
            raise ValueError('unrecognized tracking event')
        actor, *args = action.groups()
        if actor not in names:
            raise ValueError('tracking actor was never introduced')
        value = next(arg for arg in args if arg is not None)
        if move:
            positions[actor] = value
            values.add(value)
            for obj, owner in held.items():
                if owner == actor:
                    traces[obj].append(fact)
            events.append((actor, 'move', value))
        elif pickup:
            if value not in traces or value in held or positions[value] != positions[actor]:
                raise ValueError('pickup requires an unheld object at the same place')
            held[value] = actor
            traces[value].append(fact)
            events.append((actor, 'pickup', value))
        else:
            if held.get(value) != actor:
                raise ValueError('only the current holder can drop an object')
            del held[value]
            positions[value] = positions[actor]
            traces[value].append(fact)
            events.append((actor, 'drop', value))
    answer = positions[held[target]] if target in held else positions.get(target, '无法确定')
    span = check_answer(reply, answer, mode, traces.get(target), target)
    category = ('held' if target in held else 'unrecorded_object' if target not in traces
                else 'released' if any(action == 'drop' and value == target for _, action, value in events) else 'stationary')
    return (answer, names, (tuple(sorted(initial)), tuple(events)), target, len(facts), category,
            [], values, [span], {})


# The following grammar maps visible user wording to actor/slot assertions and
# queries. No saved previous value, generated gold or assistant claim enters it.
STATE_FACTS = (
    ('name', rf'(?:我叫|我的名字是)({NAME})'),
    ('pet', rf'(?:我的小狗叫|我家小狗的名字是)({NAME})'),
    ('identifier', rf'(?:我的编号是|请记下我的编号)({NUMBER})'),
    ('place', r'(?:我现在在|我现在的位置是)([一-龯]{2,4})'),
)
STATE_QUERIES = {
    '我叫什么名字？': ('name', False), '你还记得我的名字吗？': ('name', False),
    '我的小狗叫什么名字？': ('pet', False), '我说的那只小狗，它叫什么？': ('pet', False),
    '我的编号现在是多少？': ('identifier', False), '你还记得我的编号吗？': ('identifier', False),
    '我现在在哪儿？': ('place', False), '你还记得我在哪个地方吗？': ('place', False),
    '更正前我叫什么名字？': ('name', True), '更正前我的小狗叫什么？': ('pet', True),
    '更正前我的编号是多少？': ('identifier', True), '更正前我在哪里？': ('place', True),
}
CURRENT = {'name': '你叫{}。', 'pet': '你的小狗叫{}。', 'identifier': '你的编号是{}。', 'place': '你在{}。'}
PREVIOUS = {'name': '你之前说你叫{}。', 'pet': '你之前说你的小狗叫{}。',
            'identifier': '你之前报的编号是{}。', 'place': '你之前说你在{}。'}


def check_state(turns):
    names, current, previous = set(), {}, {}
    changes, queries, codes, spans = [], [], [], []
    values = set()
    answer = None
    for turn, (question, reply) in enumerate(turns):
        if question in STATE_QUERIES:
            slot, old = STATE_QUERIES[question]
            answer = previous.get(slot) if old else current.get(slot)
            queries.append((slot, old))
            if answer is None:
                expected = '记录里没有更正前的信息。' if old else '我还不知道。'
                answer = '无法确定'
            else:
                expected = (PREVIOUS if old else CURRENT)[slot].format(answer)
                spans.append(span_at(2 * turn + 1, len(expected) - len(answer) - 1, answer))
            if reply != expected:
                raise ValueError('assistant state answer disagrees with the visible user history')
            continue
        facts = sentences(question)
        updates = []
        for fact in facts:
            prefix = re.match(r'(?:更正一下|刚才说错了)，', fact)
            body = fact[prefix.end():] if prefix else fact
            matched = False
            for slot, pattern in STATE_FACTS:
                match = re.fullmatch(pattern, body)
                if match:
                    matched = True
                    break
            if not matched:
                raise ValueError('unrecognized user state declaration')
            value = match[1]
            values.add(value)
            if slot in ('name', 'pet'):
                names.add(checked_name(value))
            if slot == 'identifier':
                codes.append(value)
            if prefix:
                if slot not in current or current[slot] == value:
                    raise ValueError('correction requires a different prior value for the same slot')
                previous[slot] = current[slot]
            elif slot in current:
                raise ValueError('existing state must be explicitly corrected')
            current[slot] = value
            updates.append((slot, bool(prefix), value))
        kinds = {was_corrected for _, was_corrected, _ in updates}
        expected = '好，按你说的更新了。' if kinds == {True} else '好，我记下了。'
        if not updates or len(kinds) > 1 or reply != expected:
            raise ValueError('assistant acknowledgment disagrees with the visible user update')
        changes.append(tuple(sorted(updates)))
        answer = None
    if answer is None or not queries:
        raise ValueError('state dialogue must finish with a resolved history question')
    focus = next((slot for slot, old in queries if old), queries[-1][0])
    status = 'updated' if focus in previous else 'unchanged' if focus in current else 'unknown'
    return answer, names, changes, queries, len(turns), f'{focus}_{status}', codes, values, spans, {}


COPY_FIELDS = {
    '登记表上的姓名是': ('name', NAME), '草稿上的姓名是': ('name', NAME),
    '屏幕上显示的是': ('mixed', CODE), '纸条上记的是': ('mixed', CODE),
    '借书卡上的编号是': ('numeric', NUMBER), '旧卡上的编号是': ('numeric', NUMBER),
    '计时器显示的结果是': ('result', NUMBER), '我猜的结果是': ('result', NUMBER),
    '盒子上的编号是': ('numeric', NUMBER), '袋子上的编号是': ('numeric', NUMBER),
}
COPY_QUERIES = {
    '请原样写出登记表上的姓名。': '登记表上的姓名是', '只抄登记表上的姓名。': '登记表上的姓名是',
    '请原样写出草稿上的姓名。': '草稿上的姓名是', '只抄草稿上的姓名。': '草稿上的姓名是',
    '请把屏幕上的内容原样抄下来。': '屏幕上显示的是', '原样抄写屏幕上的内容。': '屏幕上显示的是',
    '请照抄纸条上的内容。': '纸条上记的是', '请原样写出纸条上的内容。': '纸条上记的是',
    '请原样抄下借书卡上的编号。': '借书卡上的编号是', '请只写出借书卡上的编号。': '借书卡上的编号是',
    '请原样抄下旧卡上的编号。': '旧卡上的编号是', '请只写出旧卡上的编号。': '旧卡上的编号是',
    '请原样写出计时器显示的结果。': '计时器显示的结果是', '只抄计时器上的结果。': '计时器显示的结果是',
    '请原样写出我猜的结果。': '我猜的结果是', '只写我猜的结果。': '我猜的结果是',
    '请原样抄下盒子上的编号。': '盒子上的编号是', '只写盒子上的编号。': '盒子上的编号是',
    '请原样抄下袋子上的编号。': '袋子上的编号是', '只写袋子上的编号。': '袋子上的编号是',
}
COPY_FIELD_PAIRS = (
    ('登记表上的姓名是', '草稿上的姓名是'), ('屏幕上显示的是', '纸条上记的是'),
    ('借书卡上的编号是', '旧卡上的编号是'), ('计时器显示的结果是', '我猜的结果是'),
    ('盒子上的编号是', '袋子上的编号是'),
)


def check_copy(turns):
    if len(turns) == 2:
        context, acknowledgment = turns[0]
        if not context.endswith('。') or acknowledgment != '好，我记下了。':
            raise ValueError('missing or unsupported copy acknowledgment')
        context = context[:-1]
        query, reply = turns[1]
    elif len(turns) == 1:
        question, reply = turns[0]
        context, separator, query = question.partition('。')
        if not separator:
            raise ValueError('copy requires an actual source text')
    else:
        raise ValueError('unknown copy dialogue structure')
    target = COPY_QUERIES.get(query)
    values = {}
    names, codes = set(), []
    for clause in context.split('，'):
        field = next((field for field in COPY_FIELDS if clause.startswith(field)), None)
        if field is None or field in values:
            raise ValueError('unknown or duplicate copy field')
        category, grammar = COPY_FIELDS[field]
        value = clause[len(field):]
        if not re.fullmatch(grammar, value):
            raise ValueError('copy source value has an invalid format')
        if category == 'name':
            names.add(checked_name(value))
        else:
            codes.append(value)
        values[field] = value
    field_pair = next((pair for pair in COPY_FIELD_PAIRS if set(pair) == values.keys()), None)
    if target not in values or field_pair is None or len(set(values.values())) != 2:
        raise ValueError('copy question requires a unique source and a distinct distractor')
    if values[target] != reply:
        raise ValueError('assistant must copy the selected text character for character')
    shape = {'field_pair': COPY_FIELD_PAIRS.index(field_pair), 'target_field': field_pair.index(target),
             'display_first_field': field_pair.index(next(iter(values))), 'target_position': list(values).index(target),
             'displayed_values': list(values.values()), 'turns': len(turns)}
    return (reply, names, tuple(sorted(values.items())), target, len(turns), COPY_FIELDS[target][0],
            codes, set(values.values()), [span_at(2 * len(turns) - 1, 0, reply)], {'copy_shape': shape})


def semantic_digest(parts):
    payload = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def observed_critical_spans(messages, values):
    spans = []
    candidates = sorted(values, key=lambda value: (-len(value), value))
    for index in range(1, len(messages), 2):
        body = messages[index]['content']
        cursor = 0
        while cursor < len(body):
            value = next((value for value in candidates if body.startswith(value, cursor)), None)
            if value:
                spans.append(span_at(index, cursor, value))
            cursor += len(value) if value else 1
    return spans


def check_source_bindings(row, checked):
    metadata = row.get('metadata', {})
    family, mode = checked['family'], checked['mode']
    split, index = row.get('split'), row.get('provenance', {}).get('index')
    if split not in ('train', 'dev', 'sealed') or type(index) is not int or index < 0:
        raise ValueError('context split or source index is invalid')
    parent = f'{SOURCE_VERSION}:{split}:{family}:{index}'
    if row.get('id') != f'{parent}:{mode}' or any(row.get(key) != parent for key in ('source_document_id', 'fact_id')):
        raise ValueError('row, parent or fact identity disagrees with provenance')
    capability = {'direct': 'reasoning', 'proof': 'cot', 'dialogue': 'user_state'}[mode]
    if row.get('capability') != capability or metadata.get('offline_family') != family:
        raise ValueError('capability or family disagrees with the source view')
    if row.get('critical_span_contract') != 'literal-slots-v1':
        raise ValueError('context row must declare complete literal critical spans')
    if (metadata.get('entities') != checked['names'] or metadata.get('critical_values') != checked['critical_values']
            or metadata.get('subtype') != checked['category'] or metadata.get('level') != checked['level']):
        raise ValueError('entity, critical value or other metadata disagrees with visible text')
    for key in ('answer_spans', 'critical_spans'):
        spans = row.get(key)
        if spans != checked[key] or any(any(type(value) is not int for value in span.values()) for span in spans):
            raise ValueError(f'{key} must cover complete text-derived values at their exact positions')


def validate(row, *, check_bindings=True):
    """Derive the answer, visible semantic keys and names from the row text."""
    if row.get('schema') != 'tinygpt-course-row-v1':
        raise ValueError('invalid row schema')
    messages = row['messages']
    checked_messages(messages)
    contents = [message['content'] for message in messages]
    if any(name in content for name in FORBIDDEN_NAMES for content in contents):
        raise ValueError('reserved evaluation name in visible text')
    turns = list(zip(contents[::2], contents[1::2]))
    family, mode = row['category'], row['format']
    if family in ('location', 'tracking') and len(turns) == 1:
        check = check_location if family == 'location' else check_tracking
        observed = check(*turns[0], mode)
    elif family in ('state', 'copy') and mode == 'dialogue':
        check = check_state if family == 'state' else check_copy
        observed = check(turns)
    else:
        raise ValueError('invalid context family, mode or turn count')
    answer, names, facts, query, level, category, codes, values, spans, axes = observed
    critical = names | values
    result = {
        'family': family, 'mode': mode, 'answer': answer, 'names': sorted(names),
        'world_key': semantic_digest([family, facts]), 'fact_key': semantic_digest([family, facts, query]),
        'level': level, 'category': category, 'identifiers': codes,
        'answer_spans': spans, 'critical_values': sorted(critical),
        'critical_spans': observed_critical_spans(messages, critical),
        **axes,
    }
    if check_bindings:
        check_source_bindings(row, result)
    return result


def total_variation(left, right):
    total_left, total_right = sum(left.values()), sum(right.values())
    if not total_left or not total_right:
        return None
    return round(sum(abs(left.get(key, 0) / total_left - right.get(key, 0) / total_right)
                     for key in left.keys() | right.keys()) / 2, 9)


def collect_partitions(rows, *, expected_counts=None, name_pool=None):
    ids, exact_messages, question_sequences = set(), set(), set()
    worlds, parent_splits, fact_splits = {}, {}, {}
    names_by_split, codes_by_split, stats = {}, {}, {}
    for split, partition in rows.items():
        names, codes, parents, fact_keys = set(), set(), set(), set()
        world_modes = {}
        world_families, world_categories, location_answers = Counter(), Counter(), Counter()
        alternative_positions, world_name_lengths = Counter(), Counter()
        copy_cells, code_profiles, shortcut_hits = Counter(), Counter(), Counter()
        numeric_copy_rows, critical_count = 0, 0
        world_indices = {}
        counts = {key: Counter() for key in ('family', 'mode', 'category', 'level', 'turns', 'id_lengths',
                                            'assistant_turns_with_answer_span')}
        largest, input_chars, output_chars, qa_pairs, retrieval_pairs = 0, 0, 0, 0, 0
        for row in partition:
            result = validate(row)
            if row['split'] != split or row['id'] in ids:
                raise ValueError('invalid partition assignment or duplicate row id')
            ids.add(row['id'])
            messages = row['messages']
            contents = tuple(message['content'] for message in messages)
            questions = contents[::2]
            question_key = questions
            if contents in exact_messages or question_key in question_sequences:
                raise ValueError('duplicate visible dialogue or question')
            exact_messages.add(contents)
            question_sequences.add(question_key)
            parent, fact_id = row['source_document_id'], row['fact_id']
            world, fact_key = result['world_key'], result['fact_key']
            binding = (split, parent, fact_id, fact_key)
            existing = worlds.setdefault(world, binding)
            if existing != binding:
                raise ValueError(f'semantic world collision outside paired views: {parent}, {existing[1]}')
            if parent_splits.setdefault(parent, (split, world)) != (split, world):
                raise ValueError('parent identifier repeats across worlds or splits')
            if fact_splits.setdefault(fact_id, (split, fact_key)) != (split, fact_key):
                raise ValueError('fact identifier repeats across facts or splits')
            previous_modes = world_modes.setdefault(world, set())
            if result['mode'] in previous_modes:
                raise ValueError('only one row per world and view is allowed')
            if not previous_modes:
                world_families[result['family']] += 1
                world_categories[result['category']] += 1
                world_indices.setdefault(result['family'], set()).add(row['provenance']['index'])
                world_name_lengths.update(str(len(name)) for name in result['names'])
                if result['family'] == 'location':
                    location_answers[result['answer']] += 1
                    if result['alternative_position'] is not None:
                        alternative_positions[str(result['alternative_position'] + 1)] += 1
                if result['family'] == 'copy':
                    shape = result['copy_shape']
                    cell = (shape['field_pair'], shape['target_field'], shape['display_first_field'], shape['turns'])
                    copy_cells[':'.join(map(str, cell))] += 1
                    if result['category'] != 'name':
                        numeric_copy_rows += 1
                        first, second = shape['displayed_values']
                        profile = f'{len(first)}:{int(first.startswith("0"))}/{len(second)}:{int(second.startswith("0"))}'
                        code_profiles[f'{shape["field_pair"]}:{profile}'] += 1
                        target = shape['target_position']
                        guesses = {'first': 0, 'second': 1,
                                   'primary_field': shape['display_first_field'],
                                   'leading_zero_then_first': int(not first.startswith('0') and second.startswith('0')),
                                   'shorter_then_first': int(len(first) > len(second)),
                                   'longer_then_first': int(len(first) < len(second))}
                        for rule, guess in guesses.items():
                            shortcut_hits[rule] += target == guess
            previous_modes.add(result['mode'])
            parents.add(parent)
            fact_keys.add(fact_key)
            names.update(result['names'])
            codes.update(result['identifiers'])
            for key in ('family', 'mode', 'category', 'level'):
                counts[key][str(result[key])] += 1
            for code in result['identifiers']:
                counts['id_lengths'][str(len(code))] += 1
            turns = len(messages) // 2
            counts['turns'][str(turns)] += 1
            qa_pairs += turns
            if result['family'] in ('location', 'tracking', 'copy'):
                retrieval_pairs += 1
            else:
                retrieval_pairs += sum(content in STATE_QUERIES for content in questions)
            counts['assistant_turns_with_answer_span'][str(len(result['answer_spans']))] += 1
            critical_count += len(result['critical_spans'])
            input_chars += sum(map(len, questions))
            output_chars += sum(map(len, contents[1::2]))
            largest = max(largest, sum(map(len, contents)))
        if any(modes not in ({'direct', 'proof'}, {'dialogue'}) for modes in world_modes.values()):
            raise ValueError('unpaired direct or proof view')
        if expected_counts is not None:
            expected = expected_counts[split]
            if (set(world_indices) != {'location', 'tracking', 'state', 'copy'}
                    or any(world_families[family] != expected or indices != set(range(expected))
                           for family, indices in world_indices.items())):
                raise ValueError('world indices do not cover the declared per-family range')
            if expected % 40 == 0 and (
                    len(copy_cells) != 40 or set(copy_cells.values()) != {expected // 40}
                    or any(hits * 2 != numeric_copy_rows for hits in shortcut_hits.values())):
                raise ValueError('complete copy blocks must balance fields, display order and shortcuts')
        if abs(alternative_positions['1'] - alternative_positions['2']) > 1:
            raise ValueError('ambiguous location queries must balance both alternative positions')
        if name_pool and split in name_pool and not names <= set(name_pool[split]):
            raise ValueError('visible name is outside its frozen partition pool')
        for previous in names_by_split:
            if names & names_by_split[previous] or codes & codes_by_split[previous]:
                raise ValueError('visible person name or identifier crosses partitions')
        names_by_split[split], codes_by_split[split] = names, codes
        stats[split] = {
            'rows': len(partition), 'unique_worlds': len(parents), 'unique_facts': len(fact_keys),
            'unique_names': len(names), 'name_prefixes': dict(sorted(Counter(name[0] for name in names).items())),
            'name_lengths': dict(sorted(Counter(str(len(name)) for name in names).items())),
            'world_name_lengths': dict(sorted(world_name_lengths.items())),
            'unique_identifiers': len(codes), 'leading_zero_identifiers': sum(code.startswith('0') for code in codes),
            'message_pairs': qa_pairs, 'retrieval_questions': retrieval_pairs,
            'worlds_by_family': dict(sorted(world_families.items())),
            'worlds_by_category': dict(sorted(world_categories.items())),
            'location_answers_by_world': dict(sorted(location_answers.items())),
            'possible_location_query_position': dict(sorted(alternative_positions.items())),
            'literal_critical_spans': critical_count,
            'copy_structure': {'field_query_display_turn_cells': dict(sorted(copy_cells.items())),
                               'numeric_profiles_by_field_pair': dict(sorted(code_profiles.items())),
                               'numeric_rows': numeric_copy_rows,
                               'no_query_heuristic_correct': dict(sorted(shortcut_hits.items()))},
            'user_characters': input_chars, 'assistant_characters': output_chars,
            'max_message_characters_per_row': largest,
            'counts_by': {key: dict(sorted(counter.items())) for key, counter in counts.items()},
            'wrong_rows': 0,
        }
    for split in ('dev', 'sealed'):
        if 'train' not in stats or split not in stats:
            continue
        train, holdout = stats['train'], stats[split]
        held_names = holdout['world_name_lengths']
        train_names = train['world_name_lengths']
        stats[split]['structure_tv_vs_train'] = {
            'name_lengths_per_world': total_variation(train_names, held_names),
            'name_lengths_matched_3_4': total_variation(
                {key: val for key, val in train_names.items() if key in ('3', '4')},
                {key: val for key, val in held_names.items() if key in ('3', '4')}),
            'unique_name_lengths': total_variation(train['name_lengths'], holdout['name_lengths']),
            'copy_numeric_profiles': total_variation(train['copy_structure']['numeric_profiles_by_field_pair'],
                                                     holdout['copy_structure']['numeric_profiles_by_field_pair']),
        }
    return stats


def validate_directory(directory):
    directory = Path(directory)
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('schema') != 'elementary-core-context-v2':
        raise ValueError('wrong source manifest version')
    for source, expected in manifest['source_code_sha256'].items():
        path = directory / 'source-snapshot' / Path(source).name
        if file_digest(path) != expected:
            raise ValueError('source snapshot differs from the frozen manifest')
    pool = None
    if manifest.get('name_pool'):
        pool = checked_sidecar(directory, 'name-pool.json', manifest['name_pool'])
        if set(pool) not in ({'dev', 'sealed'}, {'train', 'dev', 'sealed'}):
            raise ValueError('invalid name-pool partitions')
        names = [checked_name(name) for group in pool.values() for name in group]
        if (len(set(names)) != len(names)
                or {split: len(group) for split, group in pool.items()} != manifest['name_pool']['available_names_per_partition']):
            raise ValueError('name-pool size or uniqueness differs from the frozen manifest')
    if manifest.get('historical_name_exclusion'):
        check_historical_exclusion(directory, manifest, pool)
    rows = {}
    for split in ('train', 'dev', 'sealed'):
        path = directory / f'{split}.jsonl'
        if file_digest(path) != manifest['files'][path.name]['sha256']:
            raise ValueError(f'content hash differs for {path.name}')
        with path.open(encoding='utf-8') as stream:
            rows[split] = [json.loads(line) for line in stream]
        if len(rows[split]) != manifest['files'][path.name]['rows']:
            raise ValueError(f'row count differs for {path.name}')
    stats = collect_partitions(rows, expected_counts=manifest['worlds_per_family'], name_pool=pool)
    if stats != manifest['partitions']:
        raise ValueError('partition accounting differs from frozen manifest')
    return stats


def file_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked_sidecar(directory, name, reference):
    path = directory / name
    if reference.get('path') != name or file_digest(path) != reference.get('sha256'):
        raise ValueError(f'frozen sidecar changed: {name}')
    return json.loads(path.read_text(encoding='utf-8'))


def check_historical_exclusion(directory, manifest, pool):
    evidence = checked_sidecar(directory, 'historical-name-exclusion.json', manifest['historical_name_exclusion'])
    if (not pool or evidence.get('selected_name_pool') != manifest.get('name_pool')
            or evidence.get('seed') != manifest.get('seed') or not evidence.get('sources')):
        raise ValueError('historical exclusions do not bind the frozen name pool')
    for verified in evidence['sources'].values():
        before, during, after = (verified.get(f'sha256_{stage}') for stage in ('before', 'during_scan', 'after'))
        if not isinstance(before, str) or not re.fullmatch('[0-9a-f]{64}', before) or before != during or before != after:
            raise ValueError('historical source checksums do not agree')
    for split in ('dev', 'sealed'):
        metric = evidence['candidates'][split]
        if (metric['frozen_pool_names'] != len(pool[split])
                or metric['frozen_lengths'] != dict(Counter(str(len(name)) for name in pool[split]))
                or metric['frozen_prefixes'] != len({name[0] for name in pool[split]})
                or metric['frozen_names_seen_in_scanned_sources'] != 0
                or metric['enumerated_candidates'] - metric['historical_collisions'] != metric['eligible']):
            raise ValueError('historical exclusion counts do not match the frozen pool')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    report = validate_directory(args.directory)
    print(json.dumps({split: {'rows': info['rows'], 'unique_worlds': info['unique_worlds'],
                              'wrong_rows': info['wrong_rows']} for split, info in report.items()}))
