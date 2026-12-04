"""Original offline user-state dialogues. No model calls, training or runtime routing.

Generation owns an event ledger; the separate validator reconstructs it from
natural user text. Existing destinations are never overwritten.
"""
import argparse
import collections
import copy
import hashlib
import json
import random
import re
import shutil
from datetime import datetime
from pathlib import Path

from prompt_contract import normalize_messages


ROOT = Path(__file__).resolve().parents[1]
PERSONA_PATH = ROOT / 'out/units-contract-20m-20261203/reference/persona.json'
FAMILIES = ('user_name', 'pet_name', 'third_pet', 'third_location', 'third_preference',
            'user_preference', 'plan', 'ownership', 'update', 'correction', 'withdrawal', 'pronoun', 'topic_return')
BUCKETS = ('2', '3', '4-8', '9-12')
# Full names, including the names of pets, are split-disjoint. Generic locations,
# activities and object types are shared concepts, not held-out proper entities.
GIVEN = ('安宁', '雨禾', '晓星', '子晴', '乐言', '知远', '清月', '明川', '若竹', '书林', '小溪', '晨露', '云舒', '思齐', '可欣', '嘉树')
ENTITY_POOLS = {
    split: [surname + given for surname in surnames for given in GIVEN]
    for split, surnames in [('train', '林陈刘王赵杨周吴郑孙何许'), ('dev', '沈陆程方'), ('sealed', '秦孟贺邹')]
}
PLACES = ('图书馆', '操场', '音乐教室', '美术教室', '公园', '博物馆', '书店', '游泳馆', '科技馆', '花园', '食堂', '活动室')
PREFERENCES = ('画画', '游泳', '踢足球', '弹钢琴', '看故事书', '做手工', '下象棋', '打乒乓球', '跳绳', '种花', '骑自行车', '唱歌')
BOOKS = ('故事书', '科学书', '漫画书', '童话书', '图画书', '诗集', '字典', '百科全书')
OBJECTS = ('水壶', '雨伞', '围巾', '铅笔盒', '篮球', '画册', '饭盒', '帽子',
           '手套', '足球', '跳绳', '口琴', '羽毛球拍', '手电筒', '相机', '棋盘')
ACKS = ('记住了。', '好的，我记下了。', '嗯，我会留意这件事。', '好，在这段对话里我记住了。')
CHANGE_ACK = '好的，我按最新的信息记住了。'
UNKNOWN = '目前还不能确定。'


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def prefix(persona):
    return '角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'.format(**persona)


def event_text(actor, slot, value, variant=0, change=None):
    patterns = {
        'name': ('我叫{v}。', '我的名字是{v}。', '你可以叫我{v}。'),
        'pet_name': (('我的小狗叫{v}。', '我给小狗取名叫{v}。', '我家小狗的名字是{v}。') if actor == 'user' else
                     ('{a}的小猫叫{v}。', '{a}给自己的小猫取名叫{v}。')),
        'location': ('{a}现在在{v}。', '{a}刚去了{v}。', '我告诉你，{a}目前在{v}。'),
        'preference': (('我最喜欢{v}。', '我最喜欢的是{v}。') if actor == 'user' else
                       ('{a}最喜欢{v}。', '{a}最喜欢的是{v}。')),
        'plan': ('我明天只打算去{v}。', '我明天只准备去{v}。', '明天我只想去{v}。'),
        'book': ('{a}的书包里现在只有{v}。', '{a}书包里带的书只有{v}。'),
        'held_object': ('{a}现在只替我保管{v}。', '{a}替我保管的东西只有{v}。'),
    }
    text = patterns[slot][variant % len(patterns[slot])].format(a=actor, v=value)
    if change == 'correction':
        return '更正一下，' + text
    if change == 'update':
        return '有个新变化，' + text
    return text


def forget_text(actor, slot):
    return {
        'name': '我自己的名字请先忘掉，新的名字还没告诉你。',
        'pet_name': '先忘掉我家小狗的旧名字，它的新名字还没定。',
        'plan': '刚才的计划取消了，新计划还没定。',
    }[slot]


def question_text(actor, slot, variant=0, dual=False, pronoun=False):
    if dual:
        return '我和你分别叫什么名字？'
    if pronoun:
        return ('我的同桌现在在哪里？', '说回我的同桌，他现在在哪里？', '说回我的同桌，她现在在哪里？')[variant % 3]
    patterns = {
        'name': ('那我叫什么名字？', '还记得我的名字吗？', '你能说出我的名字吗？'),
        'pet_name': (('我的小狗叫什么名字？', '还记得我家小狗的名字吗？', '你说说我的小狗叫啥？') if actor == 'user' else
                     ('{a}的小猫叫什么名字？', '还记得{a}家小猫的名字吗？')),
        'location': ('{a}现在在哪里？', '还记得{a}目前在哪儿吗？', '刚才说{a}在哪里？'),
        'preference': (('我喜欢什么？', '还记得我最喜欢什么吗？') if actor == 'user' else
                       ('{a}喜欢什么？', '还记得{a}最喜欢什么吗？')),
        'plan': ('我明天打算去哪里？', '还记得我明天的计划吗？', '明天我准备去哪儿？'),
        'book': ('{a}的书包里是什么书？', '还记得{a}书包里装的什么书吗？'),
        'held_object': ('{a}在替我保管什么？', '我把什么交给{a}保管了？'),
    }
    return patterns[slot][variant % len(patterns[slot])].format(a=actor)


def answer_text(actor, slot, value, persona, dual=False, pronoun=False):
    if dual:
        return (f'你叫{value}，我叫{persona["name"]}。' if value is not None else
                f'你还没有告诉我你的名字，我叫{persona["name"]}。')
    if value is None:
        return UNKNOWN
    if pronoun:
        return f'你的同桌在{value}。'
    if slot == 'name':
        return f'你叫{value}。'
    if slot == 'pet_name':
        return f'你的小狗叫{value}。' if actor == 'user' else f'{actor}的小猫叫{value}。'
    if slot == 'location':
        return f'{actor}在{value}。'
    if slot == 'preference':
        return f'你最喜欢{value}。' if actor == 'user' else f'{actor}最喜欢{value}。'
    if slot == 'plan':
        return f'你明天打算去{value}。'
    if slot == 'book':
        return f'{actor}的书包里是{value}。'
    if slot == 'held_object':
        return f'{actor}在替你保管{value}。'
    raise ValueError(slot)


def value_pool(slot, split):
    if slot in ('name', 'pet_name'):
        return ENTITY_POOLS[split]
    return {'location': PLACES, 'plan': PLACES, 'preference': PREFERENCES,
            'book': BOOKS, 'held_object': OBJECTS}[slot]


def make_scene(index, split, family, bucket, persona, seed=20261203):
    """Deterministic scene with independently auditable event/query metadata."""
    digest = hashlib.sha256(f'{seed}/{split}/{family}/{bucket}/{index}'.encode()).digest()
    rng = random.Random(int.from_bytes(digest, 'big'))
    turns = int(bucket) if bucket in ('2', '3') else rng.randint(*(map(int, bucket.split('-'))))
    names = rng.sample(ENTITY_POOLS[split], 9)
    person, other, dog = names[:3]
    dual = family == 'user_name' and index % 3 == 0
    pronoun = family == 'pronoun'
    actor, slot = {
        'user_name': ('user', 'name'), 'pet_name': ('user', 'pet_name'),
        'third_pet': (person, 'pet_name'), 'third_location': (person, 'location'),
        'third_preference': (person, 'preference'), 'user_preference': ('user', 'preference'),
        'plan': ('user', 'plan'), 'ownership': (person, ('book', 'held_object')[index % 2]),
        'update': ('user', ('pet_name', 'preference', 'plan')[index % 3]),
        'correction': ('user', ('name', 'pet_name', 'plan')[index % 3]),
        'withdrawal': ('user', ('name', 'pet_name', 'plan')[index % 3]),
        'pronoun': (person, 'location'),
        'topic_return': (person, ('pet_name', 'preference', 'location', 'book', 'held_object')[index % 5]),
    }[family]
    state, events, queries, messages, structure = {}, [], [], [], []
    focus = None

    def choose_value(s, a):
        options = list(value_pool(s, split))
        if s in ('name', 'pet_name'):
            # Reserve all person roles and distinct initial name/pet aliases;
            # later renaming must not accidentally turn the user into a third
            # person or give two different roles the same visible name.
            used = set(names[:7])
            used.update(v for (_, key), v in state.items() if key in ('name', 'pet_name'))
            used.update(e['value'] for e in events if e['slot'] in ('name', 'pet_name') and e['value'])
            options = [v for v in options if v not in used]
        elif s == 'held_object':
            occupied = {v for (owner, key), v in state.items() if key == 'held_object' and owner != a}
            options = [v for v in options if v not in occupied]
        return rng.choice(options)

    def put(a, s, v, texts, evs, change=None, pronoun_event=False):
        nonlocal focus
        template_count = {'name': 3, 'pet_name': 3 if a == 'user' else 2, 'location': 3,
                          'preference': 2, 'plan': 3, 'book': 2, 'held_object': 2}[s]
        template = rng.randrange(2 if pronoun_event else template_count)
        text = event_text(a, s, v, template, change)
        if pronoun_event:
            text = ('他' if index % 2 else '她') + text[len(a):]
        texts.append(text)
        ev = {'turn': len(messages) // 2, 'op': 'set', 'actor': a, 'slot': s, 'value': v}
        state[(a, s)] = v
        evs.append(ev)
        structure.append(f'{change or "set"}:{"user" if a == "user" else "person"}:{s}:v{template % 6}:{int(pronoun_event)}')

    # Initial facts vary in order, count, phrasing and role, including unrelated
    # state slots. Their actual event sequences are reported after normalizing names.
    first_value = names[4] if slot == 'name' else names[2 if actor == 'user' else 3] if slot == 'pet_name' else rng.choice(value_pool(slot, split))
    initial = [(actor, slot, first_value)]
    extras = [('user', 'name', names[4]), ('user', 'pet_name', dog),
              (other, 'location', rng.choice(PLACES)), (other, 'preference', rng.choice(PREFERENCES)),
              (person, 'book', rng.choice(BOOKS))]
    rng.shuffle(extras)
    used_keys = {(actor, slot)}
    for extra in extras[:rng.randrange(4)]:
        if extra[:2] not in used_keys:
            initial.append(extra)
            used_keys.add(extra[:2])
    rng.shuffle(initial)
    texts, evs = [], []
    for a, s, v in initial:
        if pronoun and a == actor and s == slot:
            # Introduce the referent immediately before its pronoun, so another
            # named distractor cannot become the nearest possible antecedent.
            texts.append(f'我的同桌是{person}。')
            focus = person
            evs.append({'turn': 0, 'op': 'focus', 'actor': person, 'slot': 'focus', 'value': person})
            structure.append('focus')
        put(a, s, v, texts, evs, pronoun_event=pronoun and a == actor and s == slot)

    change_family = family in ('update', 'correction', 'withdrawal')
    change_turn = rng.randrange(turns - 1) if change_family else None

    def change_now(texts, evs):
        if family == 'withdrawal':
            texts.append(forget_text(actor, slot))
            state.pop((actor, slot), None)
            evs.append({'turn': len(messages) // 2, 'op': 'forget', 'actor': actor, 'slot': slot, 'value': None})
            structure.append('forget:' + slot)
        else:
            new_value = choose_value(slot, actor)
            while new_value == state[(actor, slot)]:
                new_value = choose_value(slot, actor)
            put(actor, slot, new_value, texts, evs, family)

    if change_turn == 0:
        change_now(texts, evs)
    messages.extend([{'role': 'user', 'content': ''.join(texts)}, {'role': 'assistant', 'content': rng.choice(ACKS)}])
    events.extend(evs)

    for turn in range(1, turns):
        texts, evs = [], []
        is_final = turn == turns - 1
        is_change = turn == change_turn
        # Intervening queries and varied unrelated facts make longer dialogues
        # genuine state sequences, rather than padded repeated acknowledgements.
        ask = is_final or (not is_change and rng.random() < .34)
        if not is_final and (not ask or rng.random() < .55):
            # Returning to the same distracting entity can update its own slot.
            da = rng.choice([other, names[5], names[6], 'user'])
            ds = rng.choice(['location', 'preference', 'book', 'held_object']) if da != 'user' else rng.choice(['preference', 'plan', 'pet_name'])
            if (da, ds) == (actor, slot):
                da, ds = other, 'location'
            put(da, ds, choose_value(ds, da), texts, evs,
                'update' if (da, ds) in state else None)
        if is_change:
            change_now(texts, evs)
        if ask:
            qa, qs = (actor, slot) if is_final or not state or rng.random() < .6 else rng.choice(list(state))
            qp = pronoun and (qa, qs) == (actor, slot)
            qd = dual and (qa, qs) == (actor, slot)
            qvariant = rng.randrange(6)
            if qp and qvariant % 3:
                qvariant = 1 if index % 2 else 2
            texts.append(question_text(qa, qs, qvariant, dual=qd, pronoun=qp))
            answer = answer_text(qa, qs, state.get((qa, qs)), persona, dual=qd, pronoun=qp)
            queries.append({'turn': turn, 'actor': qa, 'slot': qs, 'value': state.get((qa, qs)), 'dual': qd, 'pronoun': qp})
            structure.append(f'query:{"user" if qa == "user" else "person"}:{qs}:{int(qd)}:{int(qp)}')
        else:
            answer = CHANGE_ACK if is_change else rng.choice(ACKS)
        messages.extend([{'role': 'user', 'content': ''.join(texts)}, {'role': 'assistant', 'content': answer}])
        events.extend(evs)
    target_value = state.get((actor, slot))
    row = {'id': f'us-{split}-{family}-{bucket}-{index:07d}', 'capability': 'chat', 'subject': 'user_state',
           'category': family, 'scene_id': f'us-{split}-{family}-{bucket}-{index:07d}',
           'split': split, 'kind': f'user-state-{family}', 'turns': turns, 'turn_bucket': bucket,
           'messages': normalize_messages(messages), 'events': events, 'queries': queries,
           'target_state': {'actor': actor, 'slot': slot, 'value': target_value, 'dual': dual, 'pronoun': pronoun},
           'structure': structure, 'source': {'type': 'original_programmatic', 'builder': 'scripts/build_user_state_course.py'},
           'history_condition': 'history', 'deployment': False}
    return row


def history_controls(row, persona):
    """Dev-only interventions, kept separate from training; scene IDs stay grouped.

    Re-render the exchanged evidence and all intermediate assistant responses so
    neither gold history nor stale acknowledgements leak the original answer.
    Validator independently checks all three resulting natural-text dialogues.
    """
    if row['target_state']['value'] is None:
        return []
    original = copy.deepcopy(row)
    removed = copy.deepcopy(row)
    final_q = row['queries'][-1]
    removed['messages'] = [copy.deepcopy(row['messages'][-2]), {'role': 'assistant', 'content':
        answer_text(final_q['actor'], final_q['slot'], None, persona, final_q['dual'], final_q['pronoun'])}]
    # A pronoun needs its referent even when the answer evidence is removed.
    removed['events'] = []
    if final_q['pronoun']:
        removed['messages'][0]['content'] = f'我的同桌是{final_q["actor"]}。' + row['messages'][-2]['content']
        removed['events'] = [{'turn': 0, 'op': 'focus', 'actor': final_q['actor'], 'slot': 'focus', 'value': final_q['actor']}]
    removed['queries'] = [dict(final_q, turn=0, value=None)]
    removed['target_state'] = dict(row['target_state'], value=None)
    removed['turns'] = 1
    removed['turn_bucket'] = 'removed-history'
    removed['history_condition'] = 'removed'
    removed['id'] += '-removed'
    swapped = copy.deepcopy(row)
    actor, slot, old = (row['target_state'][key] for key in ('actor', 'slot', 'value'))
    candidates = [v for v in value_pool(slot, row['split']) if v != old]
    new = next((v for v in candidates if v not in dumps(row['messages'])), candidates[0])
    # Exchange every occurrence of the target value. For proper-name state this
    # can rename another referent consistently; such renaming is itself audited.
    for message in swapped['messages']:
        message['content'] = message['content'].replace(old, new)
    for event in swapped['events']:
        if event['actor'] == old:
            event['actor'] = new
        if isinstance(event['value'], str):
            event['value'] = event['value'].replace(old, new)
    for query in swapped['queries']:
        if query['actor'] == old:
            query['actor'] = new
        if isinstance(query['value'], str):
            query['value'] = query['value'].replace(old, new)
    if swapped['target_state']['actor'] == old:
        swapped['target_state']['actor'] = new
    swapped['target_state']['value'] = new
    swapped['history_condition'] = 'swapped'
    swapped['id'] += '-swapped'
    return [original, removed, swapped]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, default=ROOT / 'data/user-state-course-v1')
    ap.add_argument('--train-scenes', type=int, default=150000)
    ap.add_argument('--eval-per-cell', type=int, default=100)
    ap.add_argument('--persona', type=Path, default=PERSONA_PATH)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f'refusing to overwrite existing directory: {args.out}')
    if args.train_scenes < 0 or args.eval_per_cell < 1:
        raise SystemExit('invalid sizes')
    import validate_user_state_course as validator
    persona = json.loads(args.persona.read_text(encoding='utf-8-sig'))
    args.out.mkdir(parents=True)
    coverage = {}
    control_counts = collections.Counter()
    all_hashes = set()
    with (args.out / 'controlled-dev.jsonl').open('w', encoding='utf-8', newline='\n') as controlled:
        for split in ('train', 'dev', 'sealed'):
            counts = collections.Counter()
            skeletons, structures, template_sigs = set(), set(), set()
            numeric_skeletons = set()
            cell_skeletons = collections.defaultdict(set)
            cell_structures = collections.defaultdict(set)
            fact_events, fact_answers = collections.Counter(), collections.Counter()
            actual_tokens, maximum, seen_entities, content_chars = 0, 0, set(), 0
            cell_count = len(FAMILIES) * len(BUCKETS)
            size = args.train_scenes if split == 'train' else args.eval_per_cell * cell_count
            unique = set()
            next_indices = collections.Counter()
            duplicate_rejections = 0
            path = args.out / f'{split}.jsonl'
            with path.open('w', encoding='utf-8', newline='\n') as out:
                for n in range(size):
                    family = FAMILIES[n % len(FAMILIES)]
                    bucket = BUCKETS[(n // len(FAMILIES)) % len(BUCKETS)]
                    while True:
                        index = next_indices[(family, bucket)]
                        next_indices[(family, bucket)] += 1
                        row = make_scene(index, split, family, bucket, persona)
                        proof = validator.validate_row(row, persona, ENTITY_POOLS, check_encoding=(n < cell_count))
                        text = dumps(row['messages'])
                        dh = hashlib.sha256(text.encode()).hexdigest()
                        if dh not in all_hashes:
                            break
                        duplicate_rejections += 1
                    all_hashes.add(dh)
                    unique.add(dh)
                    out.write(dumps(row) + '\n')
                    counts[f'{family}/{bucket}'] += 1
                    counts[f'turns:{row["turns"]}'] += 1
                    counts[f'outcome:{"unknown" if row["target_state"]["value"] is None else "known"}'] += 1
                    structure_hash = hashlib.sha256(dumps(row['structure']).encode()).hexdigest()
                    structures.add(structure_hash)
                    cell_structures[family + '/' + bucket].add(structure_hash)
                    numeric_skeletons.add(hashlib.sha256(re.sub(r'\d+', '<N>', text).encode()).hexdigest())
                    template_sigs.update(row['structure'])
                    # Names removed as well as numbers: this is stronger than a
                    # digits-only skeleton, and makes renaming inflation visible.
                    skeleton = text
                    entities = {e['actor'] for e in row['events'] if e['actor'] != 'user'}
                    entities.update(e['value'] for e in row['events'] if e['slot'] in ('name', 'pet_name', 'focus') and e['value'])
                    seen_entities.update(entities)
                    for entity in sorted(entities, key=len, reverse=True):
                        skeleton = skeleton.replace(entity, '<ENTITY>')
                    skeleton = re.sub(r'\d+', '<N>', skeleton)
                    skeleton_hash = hashlib.sha256(skeleton.encode()).hexdigest()
                    skeletons.add(skeleton_hash)
                    cell_skeletons[family + '/' + bucket].add(skeleton_hash)
                    if split == 'train':
                        for event in row['events']:
                            fact_events[(event['actor'], event['slot'], event['value'], event['op'])] += 1
                        for query in row['queries']:
                            fact_answers[(query['actor'], query['slot'], query['value'], 'set' if query['value'] is not None else 'forget')] += 1
                    actual_tokens += proof['tokens']
                    maximum = max(maximum, proof['tokens'])
                    content_chars += sum(len(m['content']) for m in row['messages'])
                    if split == 'dev' and row['target_state']['value'] is not None:
                        for control in history_controls(row, persona):
                            validator.validate_row(control, persona, ENTITY_POOLS, check_encoding=False)
                            controlled.write(dumps(control) + '\n')
                            control_counts[control['history_condition']] += 1
                    if n and n % 25000 == 0:
                        print(f'{split}: {n}/{size} validated; tokens={actual_tokens}', flush=True)
            coverage[split] = {'rows': size, 'unique_scenes': len(unique), 'full_encoded_tokens': actual_tokens,
                               'content_characters': content_chars, 'max_full_encoded_tokens': maximum,
                               'entity_and_number_normalized_skeletons': len(skeletons),
                               'number_normalized_skeletons': len(numeric_skeletons),
                               'event_query_order_signatures': len(structures), 'template_event_types': sorted(template_sigs),
                               'diversity_by_cell': {cell: {'entity_number_normalized_skeletons': len(values),
                                                           'event_query_order_signatures': len(cell_structures[cell])}
                                                     for cell, values in sorted(cell_skeletons.items())},
                               'entity_pool_size': len(ENTITY_POOLS[split]), 'entities_observed': len(seen_entities),
                               'exact_duplicate_candidates_rejected': duplicate_rejections,
                               'counts': dict(sorted(counts.items())),
                               'proposed_exposure': {'copies_per_inventory_row': 1, 'final_mixture_frozen': False}}
            print(f'{split}: complete {size} scenes, {actual_tokens} tokens', flush=True)
            if split == 'train':
                with (args.out / 'train-fact-exposure.jsonl').open('w', encoding='utf-8', newline='\n') as exposure:
                    for key in sorted(set(fact_events) | set(fact_answers), key=lambda x: dumps(x)):
                        a, s, v, op = key
                        exposure.write(dumps({'actor': a, 'slot': s, 'value': v, 'op': op,
                                              'event_occurrences': fact_events[key], 'assistant_answer_occurrences': fact_answers[key],
                                              'inventory_copies': 1, 'final_mixture_frozen': False}) + '\n')
    coverage['controls'] = dict(control_counts)
    coverage['limits'] = ['Synthetic controlled dialogue; not open-domain conversation certification.',
                          'Structural diversity is finite and explicitly counted; entity renaming is not counted as new structure.',
                          'Sealed data generated and independently validated offline; no model evaluated.',
                          'One copy per inventory row is provisional, not a frozen global training mixture.']
    (args.out / 'coverage.json').write_text(json.dumps(coverage, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (args.out / 'entity-pools.json').write_text(json.dumps(ENTITY_POOLS, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (args.out / 'source').mkdir()
    for source in (Path(__file__), ROOT / 'scripts/validate_user_state_course.py', ROOT / 'scripts/test_build_user_state_course.py'):
        shutil.copyfile(source, args.out / 'source' / source.name)
    manifest = {'dataset': 'user-state-course-v1', 'deployment': False, 'training_executed': False,
                'revision': args.out.name, 'created_at': datetime.now().astimezone().isoformat(),
                'persona': {'path': str(args.persona), 'sha256': sha(args.persona)}, 'context': 2048,
                'format': 'natural untagged alternating user/assistant; character tokenizer plus persona/role/BOS/EOS',
                'generation': {'seed': 20261203, 'families': list(FAMILIES), 'turn_buckets': list(BUCKETS)},
                'split_policy': 'scene and proper-entity pools disjoint; dev opened; sealed never model-evaluated',
                'acceptance': ['per-turn content correctness', 'latest-state retention', 'whole-scene all correct',
                               'history/removed/swapped same-scene controlled all correct', 'strict EOS/newline stop',
                               'raw rolling model output without teacher corrections', 'answer-slot conditional CE'],
                'files': {p.name: {'sha256': sha(p), 'bytes': p.stat().st_size} for p in args.out.iterdir() if p.is_file()},
                'scripts': {p.name: sha(p) for p in [Path(__file__), ROOT / 'scripts/validate_user_state_course.py']},
                'coverage': coverage}
    (args.out / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
