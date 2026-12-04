"""One-pass final-output integrity review. Does not re-score model/gold answers."""
import collections
from fractions import Fraction
import hashlib
import itertools
import json
from pathlib import Path
import re
import time

from rules_independent_check import parse_expr, canonical

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data/elementary-expanded-v1'
REPORT = Path(__file__).parent / 'final-independent-integrity.json'
LABEL = re.compile(r'^\s*(?:【对话】|【作文】|【解题】|【推理】|【工具】|【推导】)\s*')
PAPER = re.compile(r'^题纸编号\d+，这个编号不参与计算。')
SUFFIX = re.compile(r'(?:只给结果。|请列出每一步算式，最后写答案。)$')
FORMULAS = [re.compile(p) for p in (r'请计算：(.+)。', r'求出(.+)的值。', r'算式(.+)等于多少？',
    r'下面算式的结果是多少：(.+)？', r'完成计算(.+)。', r'请把(.+)算出来。', r'用准确的数回答：(.+)=？', r'(.+)的计算结果是什么？')]
COMPARE = [re.compile(p) for p in (r'比较(.+)和(.+)，前者是大于、小于还是等于后者？只回答关系。',
    r'(.+)与(.+)相比是什么关系？请回答大于、小于或等于。')]
REMAINDERS = [re.compile(p) for p in (
    r'把(\d+)个球平均装进(\d+)个袋子，每袋装几个，还剩几个？只给商和余数，格式为商q，余数r。',
    r'(\d+)本书按每(\d+)本一包来分，可以装满几包，还余几本？只给商和余数，格式为商q，余数r。')]
STORIES = [(re.compile(p), op) for p, op in (
    (r'盒里原有(\d+)支铅笔，又放入(\d+)支。桌上另有\d+块橡皮，橡皮不放入盒里。现在盒里有几支铅笔？', '+'),
    (r'书架原有(\d+)本书，新添(\d+)本。旁边有\d+张桌子。书架现在共有多少本书？', '+'),
    (r'仓库先存(\d+)箱牛奶，后来运来(\d+)箱。门口有\d+辆自行车。仓库现有多少箱牛奶？', '+'),
    (r'盒里有(\d+)支铅笔，取走(\d+)支。桌上另有\d+块橡皮。盒里还剩几支铅笔？', '-'),
    (r'书架有(\d+)本书，借出(\d+)本。教室里有\d+把椅子。书架还剩多少本书？', '-'),
    (r'仓库有(\d+)箱牛奶，运走(\d+)箱。另有\d+只空袋。仓库还存多少箱牛奶？', '-'),
    (r'每盒装(\d+)支铅笔，共有(\d+)盒。旁边另放\d+块橡皮。这些盒里一共有几支铅笔？', '×'),
    (r'每排摆(\d+)盆花，共摆(\d+)排。花架边有\d+张椅子。花盆总数是多少？', '×'),
    (r'每袋放(\d+)颗糖，共有(\d+)袋。桌面还有\d+本书。袋子中共有多少颗糖？', '×'),
    (r'把(\d+)支铅笔平均分给(\d+)人，正好分完。旁边有\d+块橡皮。每人分到几支铅笔？', '÷'),
    (r'(\d+)盆花平均放在(\d+)个架子上，正好放完。另有\d+把椅子。每个架子放几盆花？', '÷'),
    (r'(\d+)颗糖平均装入(\d+)个袋子，正好装完。另有\d+本书。每袋装多少颗糖？', '÷'))]


def dumps(v): return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
def hash_text(v): return hashlib.sha256(v.encode()).hexdigest()


def normalize(messages):
    result = []
    for message in messages:
        message = dict(message)
        if message['role'] == 'user':
            text = message['content']
            while True:
                match = LABEL.match(text)
                if not match: break
                text = text[match.end():]
            message['content'] = text
        result.append(message)
    return result


def fact_key(prompt):
    """Only derive supported grammar keys; do not check/evaluate gold answers."""
    p = PAPER.sub('', prompt)
    for pattern in REMAINDERS:
        match = pattern.fullmatch(p)
        if match: return 'DIV:' + ':'.join(str(int(x)) for x in match.groups())
    for pattern in COMPARE:
        match = pattern.fullmatch(p)
        if match: return 'COMPARE:' + ':'.join(sorted(str(Fraction(x)) for x in match.groups()))
    p = SUFFIX.sub('', p)
    expression = None
    for pattern in FORMULAS:
        match = pattern.fullmatch(p)
        if match:
            expression = match[1]
            break
    if expression is None:
        for pattern, op in STORIES:
            match = pattern.fullmatch(p)
            if match:
                expression = op.join(match.groups())
                break
    if expression is None: return None
    division = re.fullmatch(r'(\d+)÷(\d+)', expression)
    if division: return 'DIV:' + ':'.join(division.groups())
    return canonical(parse_expr(expression))


def main():
    started = time.monotonic()
    manifest_path = DATA / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    config = json.loads((ROOT / 'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf-8'))
    vocabulary = json.loads((DATA / 'vocabulary.json').read_text(encoding='utf-8'))
    old = json.loads((ROOT / config['old_vocab']).read_text(encoding='utf-8'))['vocabulary']
    vocab = vocabulary['vocabulary']
    vocab_set = set(vocab)
    assert vocab.startswith(old) and len(vocab_set) == len(vocab)
    assert len(vocab) - len(old) == vocabulary['appended_count']
    persona_path = ROOT / config['persona']
    persona = json.loads(persona_path.read_text(encoding='utf-8'))
    prefix = '角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'.format(**persona)
    assert set(prefix + '问：答：\n') <= vocab_set
    assert manifest['training_ready'] is False and manifest['training_performed'] is False and manifest['deployment'] is False
    names = manifest['heldout_entity_guard']['entities']
    assert set(names) == set(config['forbidden_entities']) and len(names) == 640
    forbidden = re.compile('|'.join(map(re.escape, names)))
    source_hashes, source_lines = {}, {}
    mandatory = {}
    expected_counts = collections.Counter()
    # Read each source once for hashes. Only parse the 3004 mandatory base rows.
    for index, source in enumerate(manifest['sources']):
        cfg = config['sources'][index]
        path = Path(source['path'])
        assert source['name'] == cfg['name'] and path.resolve() == (ROOT / cfg['path']).resolve()
        sha = hashlib.sha256()
        count = 0
        if index == 0:
            with path.open('rb') as stream:
                for raw in stream:
                    sha.update(raw); count += 1
                    if b'"poem_id"' not in raw and b'"core_fact"' not in raw: continue
                    row = json.loads(raw)
                    if not (row.get('poem_id') or row.get('core_fact')): continue
                    messages = normalize(row['messages'])
                    dh = hash_text(dumps(messages))
                    assert dh not in mandatory, 'duplicate mandatory input content'
                    mandatory[dh] = (messages, row.get('poem_id'), row.get('core_fact'))
                    expected_counts['poem' if row.get('poem_id') else 'core'] += 1
        else:
            with path.open('rb') as stream:
                for block in iter(lambda: stream.read(1048576), b''):
                    sha.update(block); count += block.count(b'\n')
        assert sha.hexdigest() == source['sha256'], 'source hash mismatch'
        source_hashes[source['name']] = sha.hexdigest(); source_lines[index] = count
    assert expected_counts == {'poem': 1280, 'core': 1724}
    eval_contexts, eval_documents, eval_facts, eval_hashes = set(), set(), set(), {}
    for record in manifest['evaluation_sources']:
        sha = hashlib.sha256(); count = 0
        with Path(record['path']).open('rb') as stream:
            for raw in stream:
                sha.update(raw); count += 1
                row = json.loads(raw)
                messages = normalize(row['messages'])
                eval_contexts.add(hash_text(dumps(messages[:-1])))
                if row.get('document_id'): eval_documents.add(row['document_id'])
                if row.get('capability') == 'math':
                    try: key = fact_key(messages[0]['content'])
                    except (ValueError, AssertionError, IndexError, ZeroDivisionError): key = None
                    if key is not None: eval_facts.add(key)
        assert sha.hexdigest() == record['sha256'] and count == record['rows']
        eval_hashes[record['path']] = sha.hexdigest()
    assert len(eval_facts) == manifest['rule_fact_guard']['eval_fact_count']
    counts, caps, subjects = collections.Counter(), collections.Counter(), {}
    source_chars, source_caps = collections.Counter(), collections.defaultdict(collections.Counter)
    recognized, unverified = collections.Counter(), collections.Counter()
    actual_mandatory, poems, cores = collections.Counter(), collections.Counter(), collections.Counter()
    total = rows = maximum = minimum = 0
    train_hash, provenance_hash = hashlib.sha256(), hashlib.sha256()
    previous_order = None
    train = DATA / 'train.candidate.jsonl'
    provenance = DATA / 'provenance.jsonl'
    # One pass over final JSONL; no large set rebuilt inside this loop.
    with train.open('rb') as data, provenance.open('rb') as origins:
        for raw, origin_raw in itertools.zip_longest(data, origins):
            assert raw is not None and origin_raw is not None, 'provenance row count mismatch'
            train_hash.update(raw); provenance_hash.update(origin_raw)
            row = json.loads(raw); origin = json.loads(origin_raw)
            messages = row['messages']; n = len(messages)
            assert n and n % 2 == 0 and row.get('split', 'train') in ('train', 'training')
            content_chars = 0
            for i, message in enumerate(messages):
                assert message['role'] == ('user' if i % 2 == 0 else 'assistant')
                text = message['content']
                assert isinstance(text, str) and text.strip() and '\r' not in text and '\n' not in text
                assert LABEL.match(text) is None, 'leading task label'
                assert forbidden.search(text) is None, 'heldout entity in actual message'
                assert all(ch in vocab_set for ch in text), 'out-of-vocabulary character'
                content_chars += len(text)
            length = 2 + len(prefix) + content_chars + 3 * n
            assert length <= 2048
            maximum = max(maximum, length)
            minimum = min(minimum, length) if rows else length
            dh = hash_text(dumps(messages))
            assert row['id'] == 'expanded-' + dh
            order = (hash_text('42:' + dh), dh)
            assert previous_order is None or order > previous_order, 'shuffle order/duplicate content violation'
            previous_order = order
            context_hash = hash_text(dumps(messages[:-1]))
            assert context_hash not in eval_contexts and row.get('document_id') not in eval_documents
            index = row['source_index']
            assert type(index) is int and 0 <= index < len(manifest['sources'])
            name = manifest['sources'][index]['name']
            assert origin['id'] == row['id'] and origin['source_index'] == index
            assert origin['source_id'] == row['source_row_id']
            assert 1 <= origin['source_line'] <= source_lines[index]
            assert origin['transformations'] in ([], ['strip_known_user_task_prefix'])
            if row.get('capability') == 'math':
                try: key = fact_key(messages[0]['content'])
                except (ValueError, AssertionError, IndexError, ZeroDivisionError): key = None
                if key is None:
                    unverified[name] += 1
                    assert name != 'rule-math', 'new math grammar unexpectedly unrecognized'
                else:
                    recognized[name] += 1
                    assert key not in eval_facts, 'recognized actual math fact intersects evaluation'
            if row.get('poem_id') or row.get('core_fact'):
                assert dh in mandatory and messages == mandatory[dh][0], 'mandatory message changed or missing source'
                assert (row.get('poem_id'), row.get('core_fact')) == mandatory[dh][1:]
                actual_mandatory[dh] += 1
                if row.get('poem_id'): poems[row['poem_id']] += 1
                if row.get('core_fact'): cores[row['core_fact']] += 1
            counts[name] += 1; source_chars[name] += content_chars
            capability, subject = row['capability'], row['subject']
            caps[capability] += 1; source_caps[name][capability] += 1
            stats = subjects.setdefault(subject, {'rows': 0, 'content_tokens': 0, 'capabilities': collections.Counter(), 'categories': collections.Counter()})
            stats['rows'] += 1; stats['content_tokens'] += content_chars
            stats['capabilities'][str(capability)] += 1
            stats['categories'][str(row.get('category', subject))] += 1
            rows += 1; total += content_chars
            if rows % 200000 == 0:
                print(f'final_integrity rows={rows} chars={total} max={maximum} elapsed={time.monotonic()-started:.1f}s', flush=True)
    assert rows == manifest['rows'] and total == manifest['unique_content_tokens']
    assert dict(counts) == manifest['source_selected'] and maximum == manifest['max_encoded_sequence']
    assert set(actual_mandatory) == set(mandatory) and set(actual_mandatory.values()) == {1}
    assert len(poems) == 320 and set(poems.values()) == {4}
    assert len(cores) == 862 and set(cores.values()) == {2}
    for subject, actual in subjects.items():
        declared = manifest['subjects'][subject]
        for field in ('rows', 'content_tokens', 'capabilities', 'categories'):
            assert actual[field] == declared[field], f'subject distribution mismatch: {subject}:{field}'
    assert set(subjects) == set(manifest['subjects'])
    output_hashes = {'train.candidate.jsonl': train_hash.hexdigest(), 'provenance.jsonl': provenance_hash.hexdigest()}
    for name, expected in manifest['files'].items():
        if name not in output_hashes:
            with (DATA / name).open('rb') as stream: output_hashes[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        assert output_hashes[name] == expected['sha256'], 'final output hash mismatch'
    report = {'result': 'passed_final_inventory_integrity_not_model_capability', 'model_executed': False,
        'rows': rows, 'content_characters': total, 'one_final_output_stream': True,
        'source_hashes': source_hashes, 'evaluation_hashes': eval_hashes, 'output_hashes': output_hashes,
        'manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        'role_message_stop_contract': {'all_roles_alternate': True, 'message_CR_LF_rows': 0, 'leading_task_tag_rows': 0,
            'out_of_vocabulary_rows': 0, 'minimum_full_encoded_tokens': minimum, 'maximum_full_encoded_tokens': maximum,
            'context': 2048, 'character_vocabulary': len(vocab), 'old_character_ids_preserved': len(old), 'appended_characters': len(vocab)-len(old)},
        'sources': {name: {'rows': counts[name], 'content_characters': source_chars[name], 'capabilities': dict(source_caps[name])} for name in counts},
        'capabilities': dict(caps), 'subjects': subjects,
        'mandatory': {'all_messages_match_normalized_base_v3': True, 'poems': len(poems), 'poem_rows': sum(poems.values()),
                      'every_poem_rows': 4, 'core_facts': len(cores), 'core_rows': sum(cores.values()), 'every_core_fact_rows': 2},
        'isolation': {'forbidden_entities': len(names), 'forbidden_message_hits': 0, 'eval_context_hits': 0, 'eval_document_hits': 0,
            'recognized_actual_math_rows': dict(recognized), 'recognized_eval_math_facts': len(eval_facts), 'recognized_math_eval_intersection': 0,
            'legacy_math_outside_grammar_UNVERIFIED_rows': dict(unverified), 'global_blind_novelty_claim': False},
        'provenance_rows_aligned': rows, 'duplicate_content_rows': 0,
        'gold_oracle_repeated': False, 'elapsed_seconds': round(time.monotonic()-started, 3),
        'limits': ['Does not certify source semantic truth, balanced exposure, model knowledge, natural dialogue or capability retention.',
                   'No checkpoint, optimizer, vocabulary/position weight migration, training or deployment performed.']}
    if REPORT.exists(): raise FileExistsError(REPORT)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('result','rows','content_characters','mandatory','isolation','elapsed_seconds')}, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__': main()
