#!/usr/bin/env python3
"""Read-only, offline multi-turn corpus audit; no inference, training or routing.

Mechanical checks are deliberately narrow. UNVERIFIED is not an incorrect label.
Turn counts mean completed user/assistant pairs, including simulated tool returns.
"""
import argparse
import ast
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

from prompt_contract import normalize_messages, has_task_label

SCENE_KEYS = ('conversation_group', 'scene_group', 'group', 'case_id')
NAME = r'[\u4e00-\u9fffA-Za-z0-9]{1,16}'
NAME_FACT = re.compile(r'(?:^|[，。；])我(?:现在)?(?:叫|的名字是|的名字改为)(' + NAME + r')(?=$|[，。；！？])')
PET_FACT = re.compile(r'(?:^|[，。；])我的(小狗|小猫|宠物)(?:现在)?(?:改叫|叫|名字是)(' + NAME + r')(?=$|[，。；！？])')
USER_NAME_QUERY = re.compile(r'(?:我叫什么(?:名字)?|我的名字是什么|还记得我的名字)')
PET_QUERY = re.compile(r'我的(小狗|小猫|宠物)(?:叫什[么麼](?:名字)?|的名字是什么)')
PERSONA_NAME_QUERY = re.compile(r'^(?:那|请问)?你(?:叫什么(?:名字)?|是谁)[？?。]?$')
ARITH = re.compile(r'^(?:抱歉，)?(-?\d+)(加|减|乘|除以)(-?\d+)等于(-?\d+)(?:个|度|元)?[。！]?$')
QUERY_ARITH = re.compile(r'^(?:不对，是|请计算|帮我算(?:一下)?|请帮我计算)?(-?\d+)(加|减|乘|除以)(-?\d+)(?:等于多少|是多少)?[。？?]?$')
FOLLOWUP = re.compile(r'^(?:再|如果再|那再)(加|减|乘)(\d+)呢[？?]?$')
STORY = re.compile(r'^小明有(\d+)个苹果，吃了(\d+)个，还剩多少个[？?]?$')
HYPOTHETICAL = re.compile(r'^那如果吃了(\d+)个呢[？?]?$')
STORY_FOLLOWUP = re.compile(r'^(再买|如果又吃了)(\d+)个呢[？?]?$')


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def bucket(turns):
    return str(turns) if turns < 4 else ('4-8' if turns <= 8 else '>8')


def arithmetic(a, op, b):
    if op == '加': return a + b
    if op == '减': return a - b
    if op == '乘': return a * b
    if op == '除以' and b and a % b == 0: return a // b
    return None


def mechanical_checks(messages, persona):
    """Return exact supported checks and weak signals separately; never infer truth
    from a category/kind label or the presence of a coreference word alone.
    """
    messages = normalize_messages(messages)
    checks, signals = [], Counter()
    state = {}
    previous_scalar = None
    original_apples = None
    previous_call = None
    def check(kind, turn, expected, actual, history):
        checks.append(dict(kind=kind, turn=turn, expected=expected, actual=actual,
                           correct=expected == actual, history_dependency=history))
    for turn in range(len(messages) // 2):
        q, a = messages[turn * 2]['content'], messages[turn * 2 + 1]['content']
        # Exclude narrated/quoted/roleplay declarations from the narrow user slot parser.
        narrated = any(word in q for word in ('阅读', '段落', '小说', '故事', '材料', '扮演', '假设', '引用'))
        if not narrated:
            declarations = [('user_name', m[1]) for m in NAME_FACT.finditer(q)]
            declarations += [('pet_' + m[1], m[2]) for m in PET_FACT.finditer(q)]
            for key, value in declarations:
                if any(word in value for word in ('什么', '誰', '谁', '名字', '一下')):
                    continue
                signals[key + '_declaration'] += 1
                if key in state and state[key] != value:
                    signals[key + '_update_or_correction'] += 1
                state[key] = value
        target = None
        if USER_NAME_QUERY.search(q):
            signals['user_name_query'] += 1
            target = 'user_name'
        pet_query = PET_QUERY.search(q)
        if pet_query:
            signals['pet_name_query'] += 1
            target = 'pet_' + pet_query[1]
        if target:
            if target not in state:
                signals['queried_slot_without_recognized_local_fact_UNVERIFIED'] += 1
            else:
                value = state[target]
                accepted = {value, value + '。', '你叫' + value + '。', '你的名字是' + value + '。'}
                if target.startswith('pet_'):
                    pet = target[4:]
                    accepted |= {'你的' + pet + '叫' + value + '。', '你的' + pet + '名字是' + value + '。'}
                named = re.match(r'^(?:我|你)(?:的名字)?(?:叫|是)(' + NAME + r')(?=$|[，。；！])', a)
                if a in accepted:
                    check(target + '_binding', turn + 1, value, value, 'local_user_fact')
                elif named:
                    check(target + '_binding', turn + 1, value, named[1], 'local_user_fact')
                else:
                    signals['slot_answer_not_parsed_UNVERIFIED'] += 1
        if PERSONA_NAME_QUERY.fullmatch(q):
            signals['assistant_identity_query_not_user_memory'] += 1
            named = re.match(r'^我叫(' + NAME + r')(?=$|[，。；！])', a)
            if named and named[1] != persona.get('name'):
                signals['persona_name_difference_REVIEW_not_automatic_error'] += 1
        if '你爸爸' in q or '你的爸爸' in q:
            signals['assistant_father_query_not_user_memory'] += 1
        if '你刚才说' in q and any(word in q for word in ('哪里', '名字', '年级')):
            signals['fixed_persona_recall_not_identifiable_history_dependency'] += 1
        if turn and any(word in q for word in ('他', '她', '它', '那个', '刚才', '前面', '之前', '那如果', '再')):
            signals['coreference_surface_signal_UNVERIFIED_by_itself'] += 1
        # Validate explicit arithmetic assertions independently of their metadata.
        assertion = ARITH.fullmatch(a)
        actual = None
        if assertion:
            x, op, y, actual = int(assertion[1]), assertion[2], int(assertion[3]), int(assertion[4])
            expected = arithmetic(x, op, y)
            if expected is not None:
                check('explicit_arithmetic_assertion', turn + 1, expected, actual, 'assertion_only_not_query_alignment')
        expected_query = None
        dependency = None
        direct = QUERY_ARITH.fullmatch(q)
        if direct:
            expected_query = arithmetic(int(direct[1]), direct[2], int(direct[3]))
            dependency = 'current_question_self_contained'
            if q.startswith('不对'):
                signals['self_contained_arithmetic_correction_not_history_test'] += 1
        follow = FOLLOWUP.fullmatch(q)
        if follow and previous_scalar is not None:
            expected_query = arithmetic(previous_scalar, follow[1], int(follow[2]))
            dependency = 'previous_assistant_scalar'
        story = STORY.fullmatch(q)
        if story:
            original_apples = int(story[1])
            expected_query = original_apples - int(story[2])
            dependency = 'current_question_self_contained'
        hypothetical = HYPOTHETICAL.fullmatch(q)
        if hypothetical and original_apples is not None:
            expected_query = original_apples - int(hypothetical[1])
            dependency = 'original_user_quantity_not_latest_remainder'
        story_follow = STORY_FOLLOWUP.fullmatch(q)
        if story_follow and previous_scalar is not None:
            expected_query = previous_scalar + (1 if story_follow[1] == '再买' else -1) * int(story_follow[2])
            dependency = 'previous_assistant_scalar'
        if expected_query is not None and actual is not None:
            check('arithmetic_answer_alignment', turn + 1, expected_query, actual, dependency)
        if a.startswith('调用：'):
            signals['simulated_tool_call'] += 1
            try:
                call = json.loads(a[3:])
            except (ValueError, TypeError):
                signals['tool_call_json_invalid'] += 1
                call = None
            if call:
                args = call.get('arguments', {})
                op = {'add':'加', 'mul':'乘', 'multiply':'乘'}.get(call.get('name'))
                if op and isinstance(args, dict) and all(isinstance(args.get(k), int) for k in ('a', 'b')):
                    result = arithmetic(args['a'], op, args['b'])
                    if expected_query is not None:
                        check('tool_arithmetic_request_alignment', turn + 1, expected_query, result, dependency)
                previous_call = call
        elif q.startswith('结果：'):
            signals['user_turn_is_simulated_tool_return_not_human_memory'] += 1
            number = re.fullmatch(r'结果：(-?\d+)', q)
            if number and previous_call:
                args = previous_call.get('arguments', {})
                op = {'add':'加', 'mul':'乘', 'multiply':'乘'}.get(previous_call.get('name'))
                if op and all(isinstance(args.get(k), int) for k in ('a','b')):
                    check('simulated_tool_arithmetic_result', turn + 1,
                          arithmetic(args['a'], op, args['b']), int(number[1]), 'previous_tool_call')
            previous_call = None
        if actual is not None:
            previous_scalar = actual
    return checks, signals


def load_encoder(path):
    """Execute only the existing pure encoder function, never import torch/training."""
    tree = ast.parse(Path(path).read_text(encoding='utf-8-sig'))
    node = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'encode_row')
    namespace = {'BOS':0, 'EOS':1}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), namespace)
    return namespace['encode_row']


def verify_encoding(encode, messages, prefix):
    class CharacterEncoder:
        def encode(self, text): return [ord(char) + 2 for char in text]
    ids, mask = encode({'messages': messages}, CharacterEncoder(), prefix)
    expected_ids = [0] + [ord(c) + 2 for c in prefix]
    expected_mask = [False] * len(expected_ids)
    spans = []
    for message in messages:
        label = '问：' if message['role'] == 'user' else '答：'
        expected_ids += [ord(c) + 2 for c in label]
        expected_mask += [False] * len(label)
        content = message['content'] + '\n'
        start = len(expected_ids)
        expected_ids += [ord(c) + 2 for c in content]
        expected_mask += [message['role'] == 'assistant'] * len(content)
        if message['role'] == 'assistant': spans.append([start, len(expected_ids)])
    expected_ids.append(1); expected_mask.append(True)
    return {'passed': ids == expected_ids and mask == expected_mask,
            'tokens':len(ids), 'supervised_tokens':sum(mask), 'assistant_content_spans':spans,
            'eos_supervised': bool(mask[-1] and ids[-1] == 1)}


def audit_source(path, persona, encode, contexts, example_limit=36):
    path = Path(path)
    prefix = '角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'.format(**persona)
    turns_count, by_cap, by_kind, sources, metadata = Counter(), defaultdict(Counter), Counter(), Counter(), Counter()
    signals, check_counts, semantic_status, length_over, role_issues = Counter(), Counter(), Counter(), Counter(), Counter()
    examples, example_keys = [], set()
    unique_dialogues, skeletons = set(), set()
    scene_values = {key:set() for key in SCENE_KEYS}
    max_tokens, rows, multi, tagged_rows, tagged_users, total_user_turns = 0, 0, 0, 0, 0, 0
    encoding_checked, encoding_failed = 0, 0
    encoding_keys = set()
    scene_missing, row_id_only = 0, 0
    for line_no, line in enumerate(path.open(encoding='utf-8-sig'), 1):
        if not line.strip(): continue
        row = json.loads(line); rows += 1
        messages = row.get('messages', [])
        valid = bool(messages) and len(messages) % 2 == 0 and all(
            m.get('role') == ('assistant' if i % 2 else 'user') and isinstance(m.get('content'), str)
            for i,m in enumerate(messages))
        if not valid:
            role_issues['invalid_alternation_or_content'] += 1
            continue
        if any(not m['content'].strip() for m in messages):role_issues['empty_content'] += 1
        if any('\n' in m['content'] or '\r' in m['content'] for m in messages):role_issues['embedded_newline_Go_EncodeDialog_rejects'] += 1
        t = len(messages)//2; b = bucket(t)
        turns_count[b] += 1
        cap = row.get('subject', row.get('capability', 'unspecified'))
        kind = row.get('kind', row.get('category', row.get('task', 'unspecified')))
        by_cap[cap][b] += 1
        tags = sum(has_task_label(m['content']) for m in messages if m['role']=='user')
        total_user_turns += t; tagged_users += tags; tagged_rows += bool(tags)
        tokens = 2 + len(prefix) + sum(3 + len(m['content']) for m in messages)
        max_tokens = max(max_tokens, tokens)
        for context in contexts:
            if tokens > context:length_over[str(context)] += 1
        if t < 2:continue
        multi += 1; by_kind[str(cap)+'/'+str(kind)] += 1
        sources[str(row.get('source', 'unspecified'))] += 1
        for key in ('kind','category','source','source_version','source_revision','conversation_group','scene_group','group','case_id','provenance','source_corpus_index'):
            metadata[key] += key in row
        present = False
        for key in SCENE_KEYS:
            if key in row:
                scene_values[key].add(dumps(row[key])); present = True
        if not present:
            scene_missing += 1; row_id_only += 'id' in row
        normalized = normalize_messages(messages)
        text = dumps(normalized)
        unique_dialogues.add(hashlib.sha256(text.encode()).digest())
        skeletons.add(hashlib.sha256(re.sub(r'-?\d+', '<N>', text).encode()).digest())
        checks, row_signals = mechanical_checks(messages, persona)
        signals.update(row_signals)
        for check in checks:
            check_counts[check['kind'] + ('/correct' if check['correct'] else '/MISMATCH')] += 1
            if check['history_dependency'] not in ('assertion_only_not_query_alignment','current_question_self_contained'):
                check_counts['history_dependent_checks' + ('/correct' if check['correct'] else '/MISMATCH')] += 1
        bad = any(not check['correct'] for check in checks)
        status = 'MECHANICAL_MISMATCH' if bad else ('PARTIALLY_MECHANICALLY_VERIFIED' if checks else 'UNVERIFIED')
        semantic_status[status] += 1
        encoding_key = (cap,kind,b)
        proof = None
        if encoding_key not in encoding_keys and encoding_checked < 256:
            encoding_keys.add(encoding_key);encoding_checked += 1
            proof = verify_encoding(encode, messages, prefix)
            encoding_failed += not proof['passed']
        example_key = (str(kind), status)
        interesting = bad or row_signals.get('user_name_declaration') or row_signals.get('pet_name_query')
        if (example_key not in example_keys and len(examples) < example_limit) or (interesting and len(examples)<example_limit+8):
            example_keys.add(example_key)
            examples.append(dict(line=line_no, capability=cap, kind=kind, turns=t, status=status,
                                 metadata={k:v for k,v in row.items() if k!='messages'}, messages=messages,
                                 checks=checks, signals=dict(row_signals), encoding_example=proof))
    return dict(path=str(path.resolve()), sha256=sha(path), rows=rows, multiturn_rows=multi,
                turn_buckets=dict(turns_count), capability_turn_buckets={k:dict(v) for k,v in by_cap.items()},
                multiturn_kind_rows=dict(by_kind), multiturn_source_rows=dict(sources),
                multiturn_metadata_presence=dict(metadata), unique_exact_normalized_dialogues=len(unique_dialogues),
                unique_numeric_normalized_transcript_skeletons=len(skeletons),
                declared_scene_unique_counts={k:len(v) for k,v in scene_values.items()},
                missing_declared_scene_id_rows=scene_missing, missing_scene_but_row_id_present=row_id_only,
                semantic_status=dict(semantic_status), mechanical_check_counts=dict(check_counts), signals=dict(signals),
                tagged_rows=tagged_rows, tagged_user_turns=tagged_users, total_user_turns=total_user_turns,
                full_encoded_max_tokens=max_tokens, context_overflow_rows={str(c):length_over[str(c)] for c in contexts},
                role_and_content_issues=dict(role_issues), encoding_checks=dict(rows=encoding_checked, failures=encoding_failed,
                scope='first multi-turn row per capability/kind/turn bucket, at most256; actual extracted torch_train.encode_row with character-equivalent encoder'),
                examples=examples,
                limits=['UNVERIFIED is not an error; mechanical success is partial, not complete dialogue correctness.',
                        'Exact/skeleton uniqueness is not independently verified semantic scene diversity.',
                        'Tool-result user messages count as pairs but are not human memory conversations.',
                        'Lengths are character-token exact for this vocabulary design, before any truncation; OOV not assessed.',
                        'Source metadata is not proof that this row was sampled during an actual training run.'])


ACCEPTANCE = {
    'status':'design_only_not_executed_no_training',
    'families':['user_name_vs_assistant_persona','user_pet_name','slot_update_and_correction','coreference_and_distractor','arithmetic_state','tool_state'],
    'splits':'Separate train-fit/opened-dev/sealed new scenes. Freeze entity pools, templates, full transcripts and SHA before inference.',
    'size':'At least100 independent scenes per family and per2/3/4-8/>8-turn stratum where supported; report unsupported strata as missing.',
    'three_conditions':{
        'rolling_history':'Actual generated assistants enter subsequent prompts; score every turn and scene-all-correct.',
        'removed_history':'Same final dependent user question, persona and decoding, remove earlier scene facts. Mark information-insufficient instead of demanding unknowable original name.',
        'permuted_history':'Same final question, controlled alternate history with known different slot/value; independently recompute the expected answer and compare the counterfactual scene pair.'},
    'anti_shortcut':'For user-name/pet tasks, history removal must erase answer evidence, swapped history must change gold; fixed persona recall alone cannot pass this dependency gate.',
    'metrics':['per-turn correctness','scene-all-turns-correct','same-scene counterfactual-pair-all-correct','user/assistant role confusion','latest-update accuracy','answer-field CE','strict format','observed EOS/newline/lengthcap','full raw output','fixed six-capability retention'],
    'gate':'Preregister absolute scene/pair/format/stop targets before evaluation; no score here is a pass. Retention regression>5points blocks delivery. No silent solver or task routing at inference.'}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', action='append', required=True, help='name=path, repeatable')
    ap.add_argument('--persona',type=Path,required=True)
    ap.add_argument('--encode-source',type=Path,required=True)
    ap.add_argument('--out-prefix',type=Path,required=True)
    ap.add_argument('--contexts',type=int,nargs='+',default=[1024,2048])
    args=ap.parse_args()
    outputs=[Path(str(args.out_prefix)+suffix) for suffix in ('.json','.md','.examples.jsonl')]
    if any(p.exists() for p in outputs):raise FileExistsError('refusing overwrite of audit outputs')
    persona=json.loads(args.persona.read_text(encoding='utf-8-sig'))
    encode=load_encoder(args.encode_source)
    report=dict(schema='multiturn-course-audit-v1',created_at=datetime.now().astimezone().isoformat(),
                deployment=False,training_started=False,script_sha256=sha(__file__),
                persona_input={'path':str(args.persona),'sha256':sha(args.persona)},
                encoder_input={'path':str(args.encode_source),'sha256':sha(args.encode_source)},sources={}, acceptance=ACCEPTANCE)
    examples=[]
    for source in args.source:
        name,sep,path=source.partition('=')
        if not sep or name in report['sources']:raise ValueError('source must be unique name=path')
        value=audit_source(path,persona,encode,args.contexts)
        for example in value.pop('examples'):examples.append(dict(dataset=name,source_sha256=value['sha256'],**example))
        report['sources'][name]=value
        print(f"audited={name} rows={value['rows']} multiturn={value['multiturn_rows']}",flush=True)
    outputs[0].parent.mkdir(parents=True,exist_ok=True)
    outputs[0].write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    outputs[2].write_text(''.join(dumps(e)+'\n' for e in examples),encoding='utf-8')
    lines=['# 实际多轮课程审计','',f"生成时间：{report['created_at']}。只读离线检查，未训练、未执行模型推理。",'',
           '轮数指完整user/assistant对，包含伪装成user的工具结果；数量不能等同人类会话记忆能力。','',
           '| 来源 | 总行 | 多轮 | 1轮 | 2轮 | 3轮 | 4–8轮 | >8轮 | 唯一规范化对话 |','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for name,s in report['sources'].items():
        b=s['turn_buckets'];lines.append(f"| {name} | {s['rows']} | {s['multiturn_rows']} | {b.get('1',0)} | {b.get('2',0)} | {b.get('3',0)} | {b.get('4-8',0)} | {b.get('>8',0)} | {s['unique_exact_normalized_dialogues']} |")
        lines += ['',f'## {name} 语义与编码', '',f"语义范围：`{dumps(s['semantic_status'])}`。具体机械检查：`{dumps(s['mechanical_check_counts'])}`。",'',
                  f"姓名/宠物/人设/回指信号：`{dumps(s['signals'])}`。",'',f"自然输入：带开头任务标签行{s['tagged_rows']}，user轮{s['tagged_user_turns']}/{s['total_user_turns']}。",'',
                  f"最长完整编码{s['full_encoded_max_tokens']}；超context行`{dumps(s['context_overflow_rows'])}`；编码掩码抽查`{dumps(s['encoding_checks'])}`。",'',
                  f"缺少显式场景ID{s['missing_declared_scene_id_rows']}；其中只有row id{s['missing_scene_but_row_id_present']}。精确对话与数字归一骨架去重不是语义独立场景证明。"]
    lines += ['', '## 未执行的滚动验收合同','',json.dumps(ACCEPTANCE,ensure_ascii=False,indent=2),'',
              '真实逐轮例子、源行号与部分机械核验见同名前缀examples.jsonl；未识别语义全部UNVERIFIED，不凭词面判错。']
    outputs[1].write_text('\n'.join(lines)+'\n',encoding='utf-8')


if __name__=='__main__':main()
