"""Package explicitly selected, reviewed pools; packing alone NEVER opens training.

Input JSON: pools maps the ten names to lists of {path,sha256,origin_field?,
fact_field?}; vocab/persona/student_init path/sha256, context, exclusions.
student_init is the Go student checkpoint before append-only migration.
Sources must already be selected. This script neither samples nor cycles them.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from prompt_contract import normalize_training_messages, assert_no_task_markers
from train_comprehensive_course import BASE_QUOTAS, LEGACY_MODE, POOL_MEAN_MODE, budget_plan, persona_prefix
from course_content_budget import ContentAudit, student_budget


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def frozen_file(desc):
    path = Path(desc['path'])
    if sha(path) != desc['sha256']:
        raise ValueError(f'frozen source changed: {path}')
    return path


def checked_messages(raw):
    messages = normalize_training_messages(raw)
    assert_no_task_markers(messages)
    if not messages or len(messages) % 2:
        raise ValueError('complete user/assistant pairs required')
    for i, m in enumerate(messages):
        if m.get('role') != ('user' if i % 2 == 0 else 'assistant'):
            raise ValueError('unexpected role/order')
        text = m.get('content')
        if not isinstance(text, str) or not text.strip() or '\n' in text or '\r' in text:
            raise ValueError('empty or multiline message is outside this contract')
    return messages


def bind_terminal_answer(row, messages, field, unit_field=None):
    """Bind validated source annotations, never solve or infer answers here."""
    answer = str(row[field])
    if not answer:
        raise ValueError('empty annotated answer')
    if unit_field:
        answer += str(row[unit_field])
    text = messages[-1]['content']
    end = len(text.rstrip('。.!！?？ \t'))
    start = end-len(answer)
    if start < 0 or text[start:end] != answer:
        raise ValueError('annotated answer is not the final answer text')
    if answer[0] in '0123456789-+.' and start and text[start-1] in '0123456789.-+/':
        raise ValueError('annotated answer matches only a suffix of a different number')
    return [{'message_index': len(messages)-1, 'start': start, 'end': end}]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--inputs', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--steps', type=int)
    args = ap.parse_args()
    cfg = json.loads(args.inputs.read_text(encoding='utf-8'))
    mode=cfg.get('training_mode',LEGACY_MODE)
    if mode not in (LEGACY_MODE,POOL_MEAN_MODE):raise ValueError('unknown training mode')
    if 'student_init' not in cfg:
        raise ValueError('explicit frozen student_init Go checkpoint is required; teacher parameters cannot define this budget')
    if set(cfg['pools']) != set(BASE_QUOTAS):
        raise ValueError('exactly ten pools required')
    # Keep failure artifacts visible; never silently replace an earlier package.
    args.out.mkdir(parents=True, exist_ok=False)
    persona = json.loads(frozen_file(cfg['persona']).read_text(encoding='utf-8-sig'))
    prefix = persona_prefix(persona)
    vocab = json.loads(frozen_file(cfg['vocab']).read_text(encoding='utf-8-sig'))
    if isinstance(vocab, dict):
        vocab = vocab['vocabulary']
    vocab = list(vocab)
    if any(not isinstance(c, str) or len(c) != 1 for c in vocab) or len(set(vocab)) != len(vocab):
        raise ValueError('invalid original vocabulary')
    old_vocab = len(vocab)
    student_path = frozen_file(cfg['student_init'])
    student = json.loads(student_path.read_text(encoding='utf-8'))
    old_student_budget = student_budget(student['config'],len(student['weights']))
    if list(student['vocabulary'])!=vocab or student['config']['vocab_size']!=len(vocab)+2:
        raise ValueError('vocab must preserve the exact student initialization vocabulary')
    if cfg.get('context',2048)<student['config']['context']:
        raise ValueError('student context cannot shrink')
    characters = set(prefix)
    seen = set()
    content_audit = ContentAudit()
    manifest = {'schema': 'balanced-course-package-v2' if mode==POOL_MEAN_MODE else 'balanced-course-package-v1',
                'training_mode':mode,'resume_supported':False,'source_registry':{},'gates_passed': False,
                'deployment': False, 'pools': {}, 'content_characters': 0,
                'exclusions': cfg.get('exclusions', []), 'excluded_categories': cfg.get('excluded_categories', []),
                'replay_ratio': cfg.get('replay_ratio'), 'source_inputs_sha256': sha(args.inputs),
                'packager_sha256': sha(__file__), 'normalizer_sha256': sha(Path(__file__).with_name('prompt_contract.py')),
                'content_budget_code_sha256':sha(Path(__file__).with_name('course_content_budget.py')),
                'student_initialization':dict(path=str(student_path),sha256=sha(student_path),budget_before_migration=old_student_budget),
                'note': 'No quality approval is inferred from successful packaging; a separate frozen gate report is required.'}
    normalization = (args.out/'normalization.jsonl').open('x', encoding='utf-8')
    for pool, sources in cfg['pools'].items():
        target = args.out/(pool+'.jsonl')
        count = content = semantic_content = supervised = longest = 0
        origins = Counter()
        facts = Counter()
        inputs = []
        pool_audit = ContentAudit()
        with target.open('x', encoding='utf-8') as dest:
            for source in sources:
                path = frozen_file(source)
                cls=source.get('replay_class','unknown')
                if cls not in ('old','new','unknown'):raise ValueError('replay_class must be old/new/unknown')
                digest=source['sha256']
                prior=manifest['source_registry'].get(digest)
                if prior is not None and prior['replay_class']!=cls:
                    raise ValueError('same actual source SHA has conflicting replay classifications')
                entry=manifest['source_registry'].setdefault(digest,dict(path=str(path),paths=[],replay_class=cls,
                    classification_identity='explicit frozen source descriptor, file SHA verified by packager; not inferred from pool/category'))
                if str(path) not in entry['paths']:entry['paths'].append(str(path))
                inputs.append(source)
                with path.open(encoding='utf-8-sig') as stream:
                    for line_no, line in enumerate(stream, 1):
                        if not line.strip():
                            raise ValueError(f'{path}:{line_no}: empty row')
                        row = json.loads(line)
                        original_row_sha256=hashlib.sha256(canonical(row).encode()).hexdigest()
                        if row.get('split', 'train') != 'train':
                            raise ValueError(f'{path}:{line_no}: non-train row')
                        raw = row['messages']
                        messages = checked_messages(raw)
                        if source.get('answer_field'):
                            row['answer_spans'] = bind_terminal_answer(row, messages, source['answer_field'], source.get('answer_unit_field'))
                        elif row.get('answer_spans') and any(a['content'] != b['content'] for a,b in zip(raw,messages) if a['role']=='assistant'):
                            raise ValueError('assistant normalization requires rebinding preexisting answer spans')
                        digest = hashlib.sha256(canonical(messages).encode()).hexdigest()
                        if digest in seen:
                            raise ValueError(f'{path}:{line_no}: duplicate messages across selected pools')
                        seen.add(digest)
                        origin_field = source.get('origin_field')
                        fact_field = source.get('fact_field')
                        origin = (row.get(origin_field) if origin_field else
                                  row.get('source_document_id') or row.get('original_work_id') or row.get('poem_id') or row.get('scene_id'))
                        fact = row.get(fact_field) if fact_field else row.get('fact_id') or row.get('fact_scene')
                        if origin is None or fact is None:
                            raise ValueError(f'{path}:{line_no}: origin and fact mapping must be explicit')
                        # Independently count the current Go encoding: BOS, persona,
                        # two-char speaker marker + newline per message, ONE final EOS.
                        size = len(prefix)+sum(len(m['content'])+3 for m in messages)+1
                        if size > cfg.get('context', 2048):
                            raise ValueError(f'{path}:{line_no}: {size} inputs exceed context')
                        old_id = row.get('id')
                        row.update(id=pool+':'+digest, source_original_id=old_id,
                                   source_document_id=str(origin), fact_id=str(fact),
                                   capability=pool, messages=messages,
                                   package_source={'path': str(path), 'line': line_no, 'sha256': source['sha256'],
                                                   'original_row_sha256':original_row_sha256})
                        if raw != messages:
                            normalization.write(canonical({'id': row['id'], 'original_messages_sha256': hashlib.sha256(canonical(raw).encode()).hexdigest(),
                                                           'normalized_messages_sha256': digest, 'change': 'six task markers removed from all model messages'})+'\n')
                        dest.write(canonical(row)+'\n')
                        content_audit.add(row); pool_audit.add(row)
                        count += 1
                        content += sum(len(m['content']) for m in messages)
                        # Tool schemas, transport escaping and provided tool results
                        # are tracked in encoded content but do not pad the content gate.
                        semantic_content = pool_audit.semantic
                        supervised += sum(len(m['content'])+1 for m in messages if m['role']=='assistant')+1
                        longest = max(longest, size)
                        origins[str(origin)] += 1
                        facts[str(fact)] += 1
                        for m in messages:
                            characters.update(m['content'])
                if sha(path)!=source['sha256']:raise ValueError(f'frozen source changed during packaging: {path}')
        manifest['pools'][pool] = {'path': target.name, 'sha256': sha(target), 'rows': count,
                                   'content_characters': content, 'semantic_content_characters': semantic_content,
                                   'supervised_tokens': supervised,
                                   'max_input_tokens': longest, 'unique_origins': len(origins), 'unique_facts': len(facts),
                                   'inputs': inputs}
        manifest['pools'][pool]['content_budget'] = pool_audit.report()
        manifest['content_characters'] += content
        (args.out/(pool+'.origin-tasks.json')).write_text(json.dumps({'documents': origins, 'facts': facts}, ensure_ascii=False)+'\n', encoding='utf-8')
        print(f'packaged_pool={pool} rows={count} content_characters={content}', flush=True)
    normalization.close()
    have = set(vocab)
    vocab.extend(sorted(characters-have))
    vocab_path = args.out/'vocabulary.json'
    vocab_path.write_text(json.dumps(''.join(vocab), ensure_ascii=False)+'\n', encoding='utf-8')
    manifest['vocabulary'] = {'path': vocab_path.name, 'sha256': sha(vocab_path), 'old_characters': old_vocab,
                              'new_characters': len(vocab), 'old_ids_unchanged': True}
    manifest['semantic_content_characters'] = sum(p['semantic_content_characters'] for p in manifest['pools'].values())
    manifest['content_budget'] = content_audit.report()
    manifest['gate_semantic_content_characters'] = manifest['content_budget']['gate_semantic_content_characters']
    manifest['student_budget'] = student_budget(dict(student['config'],vocab_size=len(vocab)+2,context=cfg.get('context',2048)))
    manifest['semantic_budget_sufficient'] = manifest['gate_semantic_content_characters']>=manifest['student_budget']['minimum_semantic_content_characters']
    (args.out/'content-reuse-ledger.json').write_text(json.dumps(content_audit.ledger(),ensure_ascii=False)+'\n',encoding='utf-8')
    manifest['actual_model_message_task_marker_count'] = 0
    manifest['plan'] = budget_plan({k:v['rows'] for k,v in manifest['pools'].items()},
                                  None if mode==POOL_MEAN_MODE else 200,args.steps,mode)
    manifest['replay_provenance_complete']=all(s['replay_class']!='unknown' for s in manifest['source_registry'].values())
    (args.out/'manifest.candidate.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f'candidate_only characters={manifest["content_characters"]} feasible_steps={manifest["plan"]["feasible_steps"]}', flush=True)


if __name__ == '__main__':
    main()
