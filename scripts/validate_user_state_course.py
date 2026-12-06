"""Independent offline oracle: parse actual natural user messages, never metadata.

This bounded grammar is intentionally strict. Unsupported text, stale answers,
forged metadata, split leakage, role confusion and truncation fail closed. It is
not a runtime model router and is not a general Chinese language evaluator.
"""
import argparse
import ast
import collections
import hashlib
import json
import re
from pathlib import Path

from prompt_contract import validate_task_tag_free


ROOT = Path(__file__).resolve().parents[1]
ACKS = {'记住了。', '好的，我记下了。', '嗯，我会留意这件事。', '好，我记住你说的信息了。',
        '好的，我按最新的信息记住了。', '好，在这段对话里我记住了。'}
UNKNOWN = '目前还不能确定。'
_ENCODER = None


def natural_answer(actor, slot, value, persona, dual=False, pronoun=False):
    """Oracle answer contract implemented without importing the builder."""
    if dual:
        user = f'你叫{value}' if value is not None else '你还没有告诉我你的名字'
        return user + f'，我叫{persona["name"]}。'
    if value is None:
        return UNKNOWN
    if pronoun:
        return f'你的同桌在{value}。'
    if actor == 'user':
        formats = {'name': '你叫{}。', 'pet_name': '你的小狗叫{}。',
                   'preference': '你最喜欢{}。', 'plan': '你明天打算去{}。'}
        return formats[slot].format(value)
    formats = {'pet_name': '{}的小猫叫{}。', 'location': '{}在{}。',
               'preference': '{}最喜欢{}。', 'book': '{}的书包里是{}。',
               'held_object': '{}在替你保管{}。'}
    return formats[slot].format(actor, value)


def parse_question(text, focus):
    # Specific user patterns precede generic named-person patterns.
    fixed = {
        '那我叫什么名字？': ('user', 'name'), '还记得我的名字吗？': ('user', 'name'), '你能说出我的名字吗？': ('user', 'name'),
        '我的小狗叫什么名字？': ('user', 'pet_name'), '还记得我家小狗的名字吗？': ('user', 'pet_name'),
        '你说说我的小狗叫啥？': ('user', 'pet_name'),
        '我喜欢什么？': ('user', 'preference'), '还记得我最喜欢什么吗？': ('user', 'preference'),
        '我明天打算去哪里？': ('user', 'plan'), '还记得我明天的计划吗？': ('user', 'plan'), '明天我准备去哪儿？': ('user', 'plan'),
    }
    if text == '我和你分别叫什么名字？':
        return 'user', 'name', True, False
    if text in fixed:
        return *fixed[text], False, False
    if text in ('我的同桌现在在哪里？', '那他现在在哪里？', '那她现在在哪里？', '他现在在哪里？', '她现在在哪里？'):
        if focus is None:
            raise ValueError('pronoun has no explicit antecedent')
        return focus, 'location', False, True
    patterns = [
        (r'(.+?)的小猫叫什么名字？', 'pet_name'), (r'还记得(.+?)家小猫的名字吗？', 'pet_name'),
        (r'(.+?)现在在哪里？', 'location'), (r'还记得(.+?)目前在哪儿吗？', 'location'),
        (r'刚才说(.+?)去哪里了？', 'location'), (r'刚才说(.+?)在哪里？', 'location'),
        (r'(.+?)喜欢什么？', 'preference'), (r'还记得(.+?)最喜欢什么吗？', 'preference'),
        (r'(.+?)的书包里是什么书？', 'book'), (r'还记得(.+?)书包里装的什么书吗？', 'book'),
        (r'(.+?)在替我保管什么？', 'held_object'), (r'我把什么交给(.+?)保管了？', 'held_object'),
    ]
    for pattern, slot in patterns:
        match = re.fullmatch(pattern, text)
        if match:
            return match[1], slot, False, False
    return None


# Deliberately independently spelled parsing patterns, rather than a builder
# template table, to catch mismatched substitutions and incorrect target ledgers.
DECLARATIONS = [
    (r'我叫(.+)', 'user', 'name'), (r'我的名字是(.+)', 'user', 'name'), (r'你可以叫我(.+)', 'user', 'name'),
    (r'我的小狗(?:现在)?叫(.+)', 'user', 'pet_name'), (r'我给小狗取名叫(.+)', 'user', 'pet_name'),
    (r'我家小狗的名字是(.+)', 'user', 'pet_name'),
    (r'我喜欢(.+)', 'user', 'preference'), (r'我最喜欢的是(.+)', 'user', 'preference'),
    (r'我最喜欢(.+)', 'user', 'preference'),
    (r'我明天(?:只)?打算去(.+)', 'user', 'plan'), (r'我明天(?:只)?准备去(.+)', 'user', 'plan'), (r'明天我(?:只)?想去(.+)', 'user', 'plan'),
    (r'(.+?)的小猫叫(.+)', None, 'pet_name'), (r'(.+?)给自己的小猫取名叫(.+)', None, 'pet_name'),
    (r'(.+?)现在在(.+)', None, 'location'), (r'(.+?)刚去了(.+)', None, 'location'), (r'(.+?)目前在(.+)', None, 'location'),
    (r'(.+?)最喜欢的是(.+)', None, 'preference'), (r'(.+?)最喜欢(.+)', None, 'preference'), (r'(.+?)喜欢(.+)', None, 'preference'),
    (r'(.+?)的书包里现在只有(.+)', None, 'book'), (r'(.+?)书包里带的书只有(.+)', None, 'book'),
    (r'(.+?)的书包里装着(.+)', None, 'book'), (r'(.+?)带在书包里的书是(.+)', None, 'book'),
    (r'(.+?)现在只替我保管(.+)', None, 'held_object'), (r'(.+?)替我保管的东西只有(.+)', None, 'held_object'),
    (r'(.+?)正在替我保管(.+)', None, 'held_object'),
]
DECLARATIONS = [(re.compile(p), a, s) for p, a, s in DECLARATIONS]


def replay_messages(messages, persona):
    state, events, queries, focus, focus_gender = {}, [], [], None, None
    if not messages or len(messages) % 2:
        raise ValueError('messages must contain complete user/assistant pairs')
    validate_task_tag_free(messages)
    for i in range(0, len(messages), 2):
        user, assistant = messages[i:i + 2]
        if user.get('role') != 'user' or assistant.get('role') != 'assistant':
            raise ValueError('roles must alternate user/assistant')
        for message in (user, assistant):
            if not isinstance(message.get('content'), str) or not message['content']:
                raise ValueError('empty or non-string message')
            if '\r' in message['content'] or '\n' in message['content']:
                raise ValueError('CR/LF in message content')
        text = user['content']
        for connector in ('更正一下，', '有个新变化，', '我告诉你，'):
            text = text.replace(connector, '')
        clauses = [c for c in re.split('[。，]', text) if c]
        query_in_turn = None
        for clause in clauses:
            q = parse_question(clause, focus)
            if q:
                if query_in_turn:
                    raise ValueError('multiple questions in one supervised reply')
                a, s, dual, pronoun = q
                if pronoun:
                    gender = re.search('[他她]', clause)
                    if gender and focus_gender and gender[0] != focus_gender:
                        raise ValueError('pronoun gender changed for the same explicit referent')
                query_in_turn = {'turn': i // 2, 'actor': a, 'slot': s,
                                 'value': state.get((a, s)), 'dual': dual, 'pronoun': pronoun}
                continue
            if clause in ('你能记住吗？', '新的名字还没告诉你', '先忘掉刚才那个名字', '它的新名字还没定',
                          '新计划还没定', '说回我的同桌'):
                continue
            forget = {'我刚才说的名字请忘掉': 'name', '我还没确定小狗的名字': 'pet_name',
                      '刚才的计划取消了': 'plan', '我自己的名字请先忘掉': 'name', '先忘掉我家小狗的旧名字': 'pet_name'}
            if clause in forget:
                s = forget[clause]
                state.pop(('user', s), None)
                events.append({'turn': i // 2, 'op': 'forget', 'actor': 'user', 'slot': s, 'value': None})
                continue
            m = re.fullmatch(r'我的同桌是(.+)', clause)
            if m:
                focus = m[1]
                focus_gender = None
                if focus == state.get(('user', 'name')):
                    raise ValueError('user and third-person roles share an ambiguous name')
                events.append({'turn': i // 2, 'op': 'focus', 'actor': focus, 'slot': 'focus', 'value': focus})
                continue
            m = re.fullmatch(r'我的(.+?)交给(.+?)保管了', clause)
            parsed = (m[2], 'held_object', m[1]) if m else None
            if not parsed:
                for pattern, fixed_actor, slot in DECLARATIONS:
                    m = pattern.fullmatch(clause)
                    if m:
                        parsed = (fixed_actor, slot, m[1]) if fixed_actor else (m[1], slot, m[2])
                        break
            if parsed is None:
                raise ValueError(f'unsupported natural clause: {clause}')
            a, s, v = parsed
            if a in ('他', '她'):
                if focus is None:
                    raise ValueError('pronoun has no explicit antecedent')
                if focus_gender and a != focus_gender:
                    raise ValueError('pronoun gender changed for the same explicit referent')
                focus_gender = a
                a = focus
            if query_in_turn:
                raise ValueError('event after query changes meaning')
            if s == 'held_object' and any(key == 'held_object' and owner != a and held == v
                                          for (owner, key), held in state.items()):
                raise ValueError('same user object has two holders without a transfer event')
            if a != 'user' and a == state.get(('user', 'name')):
                raise ValueError('user and third-person roles share an ambiguous name')
            if a == 'user' and s == 'name' and (v == focus or any(owner == v for owner, _ in state)):
                raise ValueError('user and third-person roles share an ambiguous name')
            state[(a, s)] = v
            events.append({'turn': i // 2, 'op': 'set', 'actor': a, 'slot': s, 'value': v})
        if query_in_turn:
            expected = natural_answer(query_in_turn['actor'], query_in_turn['slot'], query_in_turn['value'],
                                      persona, query_in_turn['dual'], query_in_turn['pronoun'])
            if assistant['content'] != expected:
                raise ValueError(f'assistant at turn {i // 2}: expected {expected!r}, got {assistant["content"]!r}')
            queries.append(query_in_turn)
        elif assistant['content'] not in ACKS:
            raise ValueError(f'assistant acknowledgement not allowed: {assistant["content"]}')
    return {'state': state, 'events': events, 'queries': queries}


def persona_prefix(persona):
    return '角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'.format(**persona)


def encoding_proof(messages, persona):
    global _ENCODER
    # Extract the real pure encoder function through AST. No torch import, model
    # construction or training side effect is involved.
    if _ENCODER is None:
        tree = ast.parse((ROOT / 'tools/torch_train.py').read_text(encoding='utf-8'))
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'encode_row')
        namespace = {'BOS': 0, 'EOS': 1}
        exec(compile(ast.Module(body=[function], type_ignores=[]), 'actual-encode-row', 'exec'), namespace)
        _ENCODER = namespace['encode_row']

    class CharEncoder:
        def encode(self, text):
            return [ord(c) + 2 for c in text]

    ids, mask = _ENCODER({'messages': messages}, CharEncoder(), persona_prefix(persona))
    expected = 2 + len(persona_prefix(persona)) + sum(3 + len(m['content']) for m in messages)
    supervised = sum(len(m['content']) + 1 for m in messages if m['role'] == 'assistant') + 1
    if len(ids) != expected or sum(mask) != supervised or ids[-1] != 1 or not mask[-1]:
        raise ValueError('actual encoder length/mask/EOS contract mismatch')
    # Check every role, content and newline mask, not only aggregate token counts.
    cursor = 1 + len(persona_prefix(persona))
    for message in messages:
        label = '问：' if message['role'] == 'user' else '答：'
        if ids[cursor:cursor + 2] != CharEncoder().encode(label) or any(mask[cursor:cursor + 2]):
            raise ValueError('role token or role supervision mismatch')
        cursor += 2
        n = len(message['content']) + 1
        if ids[cursor:cursor + n] != CharEncoder().encode(message['content'] + '\n'):
            raise ValueError('message encoding mismatch')
        if mask[cursor:cursor + n] != [message['role'] == 'assistant'] * n:
            raise ValueError('assistant content/newline supervision mismatch')
        cursor += n
    return {'eos_supervised': True, 'assistant_count': len(messages) // 2,
            'supervised_tokens': supervised, 'actual_encoder_tokens': len(ids)}


def validate_row(row, persona, entity_pools=None, check_encoding=True):
    messages = row['messages']
    proof = replay_messages(messages, persona)
    if row.get('events') != proof['events']:
        raise ValueError(f'{row.get("id")}: metadata events disagree with actual natural user text')
    if row.get('queries') != proof['queries']:
        raise ValueError(f'{row.get("id")}: metadata queries disagree with actual natural user text')
    target = row['target_state']
    if proof['state'].get((target['actor'], target['slot'])) != target['value']:
        raise ValueError('metadata target state disagrees with replay')
    if not proof['queries'] or proof['queries'][-1]['actor'] != target['actor'] or proof['queries'][-1]['slot'] != target['slot']:
        raise ValueError('target is not final dependent query')
    if row['capability'] != 'chat' or row['subject'] != 'user_state' or row['turns'] != len(messages) // 2:
        raise ValueError('schema/turn count mismatch')
    if entity_pools:
        allowed = set(entity_pools[row['split']])
        all_entities = set().union(*(set(v) for v in entity_pools.values()))
        for event in proof['events']:
            if event['actor'] != 'user' and event['actor'] not in allowed:
                raise ValueError('proper entity actor outside split pool')
            if event['slot'] in ('name', 'pet_name', 'focus') and event['value'] is not None and event['value'] not in allowed:
                raise ValueError('proper entity value outside split pool')
        text = ''.join(m['content'] for m in messages)
        # Check the actual message text at every position, including distractors
        # and assistant replies, for other split's names.
        for entity in all_entities - allowed:
            if entity in text:
                raise ValueError('cross-split proper entity in actual message text')
    length = 2 + len(persona_prefix(persona)) + sum(3 + len(m['content']) for m in messages)
    if length > 2048:
        raise ValueError(f'full encoding length exceeds 2048: {length}')
    encoding = encoding_proof(messages, persona) if check_encoding else {'not_sampled': True}
    return {'tokens': length, 'queries': len(proof['queries']), 'encoding': encoding}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data-dir', type=Path, required=True)
    ap.add_argument('--persona', type=Path, default=ROOT / 'out/units-contract-20m-20261203/reference/persona.json')
    ap.add_argument('--report', type=Path)
    args = ap.parse_args()
    persona = json.loads(args.persona.read_text(encoding='utf-8-sig'))
    pools = json.loads((args.data_dir / 'entity-pools.json').read_text(encoding='utf-8'))
    for left in pools:
        for right in pools:
            if left != right and set(pools[left]) & set(pools[right]):
                raise ValueError('entity pools overlap')
    seen_scenes, content_hashes, report = set(), set(), {}
    for split in ('train', 'dev', 'sealed'):
        count, tokens, query_count, maximum = 0, 0, 0, 0
        encoding_cells = set()
        with (args.data_dir / f'{split}.jsonl').open(encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                if row['split'] != split or row['scene_id'] in seen_scenes:
                    raise ValueError('split or scene isolation failure')
                cell = row['category'], row['turn_bucket']
                proof = validate_row(row, persona, pools, check_encoding=cell not in encoding_cells)
                encoding_cells.add(cell)
                seen_scenes.add(row['scene_id'])
                key = hashlib.sha256(json.dumps(row['messages'], ensure_ascii=False).encode()).digest()
                if key in content_hashes:
                    raise ValueError('duplicate natural dialogue across dataset')
                content_hashes.add(key)
                count += 1
                tokens += proof['tokens']
                query_count += proof['queries']
                maximum = max(maximum, proof['tokens'])
                if count % 25000 == 0:
                    print(f'{split}: {count} independently parsed', flush=True)
        report[split] = {'rows': count, 'all_actual_user_events_and_assistant_answers_validated': True,
                         'full_encoded_tokens': tokens, 'max_tokens': maximum, 'dependent_queries': query_count,
                         'actual_encoder_mask_cells_checked': len(encoding_cells)}
    conditions, group = collections.Counter(), []
    controls = args.data_dir / 'controlled-dev.jsonl'
    with controls.open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            validate_row(row, persona, pools, check_encoding=False)
            conditions[row['history_condition']] += 1
            group.append(row)
            if len(group) == 3:
                if len({r['scene_id'] for r in group}) != 1:
                    raise ValueError('counterfactual scene mismatch')
                if [r['history_condition'] for r in group] != ['history', 'removed', 'swapped']:
                    raise ValueError('counterfactual condition mismatch')
                if group[0]['messages'][-1]['content'] == group[2]['messages'][-1]['content']:
                    raise ValueError('swapped evidence failed to change target answer')
                if group[1]['target_state']['value'] is not None:
                    raise ValueError('removed evidence did not produce unknown')
                group.clear()
    if group:
        raise ValueError('incomplete controlled group')
    manifest = json.loads((args.data_dir / 'manifest.json').read_text(encoding='utf-8'))
    hashes_checked = 0
    for name, expected in manifest['files'].items():
        digest = hashlib.sha256((args.data_dir / name).read_bytes()).hexdigest()
        if digest != expected['sha256']:
            raise ValueError(f'frozen file hash mismatch: {name}')
        hashes_checked += 1
    report['controls'] = dict(conditions)
    report['frozen_file_hashes_verified'] = hashes_checked
    report['model_evaluated'] = False
    report['result'] = 'passed_offline_data_validation_only'
    target = args.report or args.data_dir / 'validation.json'
    if target.exists():
        raise SystemExit(f'refusing to overwrite validation report: {target}')
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
