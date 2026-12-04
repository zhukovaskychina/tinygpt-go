#!/usr/bin/env python3
"""Freeze all 320 entries of the pinned Tang anthology as natural recitation QA.

Offline standard-library conversion using frozen OpenCC tables; no model training.
Evaluation is memory of trained poem text with a new instruction, not unseen poetry.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil

COMMIT = 'b8594f81a89752241442f2ce267d6f66f96704ee'
GIT_BLOB = 'd2f2e5b01722669b7280b4e016691b083dc94468'
SOURCE_PATH = '蒙学/tangshisanbaishou.json'
CANONICAL_QUIET = '床前明月光，疑是地上霜。举头望明月，低头思故乡。'
TRAIN_PROMPTS = ('请背诵{poem}的全文，只写诗句。',
                 '请完整默写{poem}，不要加标题或解释。',
                 '把{poem}从头到尾写出来，只保留原诗正文。',
                 '我想读{poem}的完整诗文，请不遗漏诗句，也不要添加说明。')
EVAL_PROMPT = '请一字不漏地复述{poem}，回答仅包含整首诗的正文。'
TASK_PREFIX = re.compile(r'^\s*【(?:对话|作文|解题|推理|工具|推导|古诗|诗歌)】')
PERSONA = '角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


class Converter:
    """Greedy longest phrase first, then single-character default target.

    OpenCC alternatives are ordered target values: use the first explicit value,
    never infer variants or perform an additional regional/idiom conversion.
    """
    def __init__(self, phrases, characters):
        self.tables = {}
        self.multiple_targets = []
        for path in (Path(phrases), Path(characters)):
            mapping = {}
            for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
                if not line or line.startswith('#'):
                    continue
                key, targets = line.split('\t', 1)
                choices = targets.split()
                if not choices:
                    raise ValueError(f'empty OpenCC target: {path}:{number}')
                mapping[key] = choices[0]
                if len(choices) > 1:
                    self.multiple_targets.append({'table': path.name, 'key': key, 'targets': choices})
            self.tables[path.name] = mapping
        self.phrases = self.tables[Path(phrases).name]
        self.characters = self.tables[Path(characters).name]
        self.max_phrase = max(map(len, self.phrases), default=0)

    def convert(self, text):
        out, pos = [], 0
        while pos < len(text):
            for size in range(min(self.max_phrase, len(text)-pos), 1, -1):
                if text[pos:pos+size] in self.phrases:
                    out.append(self.phrases[text[pos:pos+size]])
                    pos += size
                    break
            else:
                out.append(self.characters.get(text[pos], text[pos]))
                pos += 1
        return ''.join(out)


def extract_main_text(paragraphs):
    """Remove source parenthetical annotations, including cross-paragraph notes.

    All removed text is returned verbatim; never silently discard poem lines.
    Source original paragraphs remain intact in each poem record.
    """
    text = '\n'.join(paragraphs)
    notes = re.findall(r'[（(][^()（）]*[）)]', text)
    clean = re.sub(r'[（(][^()（）]*[）)]', '', text)
    if any(c in clean for c in '()（）'):
        raise ValueError('unbalanced source parentheses require editorial review')
    lines = [re.sub(r'\s+', '', line) for line in clean.splitlines() if line.strip()]
    return ''.join(lines), lines, notes


def prepare_poems(source, converter):
    poems = []
    for section in source['content']:
        for original in section['content']:
            index = len(poems) + 1
            raw_body, raw_lines, raw_notes = extract_main_text(original['paragraphs'])
            converted_lines = [converter.convert(line) for line in raw_lines]
            body = ''.join(converted_lines)
            author = converter.convert(original['author'])
            title = converter.convert(original['chapter'])
            subchapter = converter.convert(original['subchapter']) if original.get('subchapter') else None
            genre = converter.convert(section['type'])
            normalizations = []
            if title == '静夜思' and author == '李白':
                if body != CANONICAL_QUIET:
                    if body != CANONICAL_QUIET.replace('疑是地上霜。', '疑是地上霜，'):
                        raise ValueError('静夜思 source differs beyond authorized comma normalization')
                    normalizations.append({'kind': 'common_school_punctuation',
                                           'before': body, 'after': CANONICAL_QUIET,
                                           'reason': 'source first paragraph ends with comma; use common full-stop edition'})
                    body = CANONICAL_QUIET
                    converted_lines[0] = converted_lines[0].replace('疑是地上霜，', '疑是地上霜。')
            entry_hash = hashlib.sha256(canonical_json({'type': section['type'], **original}).encode()).hexdigest()
            poem = {'poem_id': f'tang300-{index:03d}-{entry_hash[:12]}', 'source_index': index,
                    'author': author, 'title': title, 'chapter': title, 'subchapter': subchapter,
                    'type': genre, 'body': body, 'body_lines': converted_lines,
                    'source_author': original['author'], 'source_chapter': original['chapter'],
                    'source_subchapter': original.get('subchapter'), 'source_type': section['type'],
                    'source_paragraphs': original['paragraphs'],
                    'converted_source_paragraphs': [converter.convert(s) for s in original['paragraphs']],
                    'source_entry_sha256': entry_hash,
                    'source_body_chars': sum(map(len, original['paragraphs'])),
                    'body_chars': len(body), 'editorial_notes': raw_notes,
                    'converted_editorial_notes': [converter.convert(n) for n in raw_notes],
                    'normalizations': normalizations, 'editorial_flags': []}
            if raw_notes:
                poem['editorial_flags'].append('source_parenthetical_variants_removed_from_recitation_preserved_in_metadata')
            if '…' in title or (subchapter and '…' in subchapter):
                poem['editorial_flags'].append('source_title_or_subtitle_contains_ellipsis')
            if re.search(r'[�□]|一作|\([^)]+\)', body):
                poem['editorial_flags'].append('unresolved_body_marker')
            if not body:
                raise ValueError(f'empty poem body: {index}')
            poems.append(poem)
    by_name = defaultdict(list)
    for p in poems:
        by_name[p['author'], p['title']].append(p)
    for p in poems:
        siblings = by_name[p['author'], p['title']]
        p['query_name'] = f"{p['author']}的《{p['title']}》"
        p['query_disambiguation'] = 'author_and_title'
        if len(siblings) > 1:
            if sum(s['type'] == p['type'] for s in siblings) == 1:
                p['query_name'] = f"{p['author']}的{p['type']}《{p['title']}》"
                p['query_disambiguation'] = 'author_title_and_genre'
            else:
                first = re.split('[，。！？；]', p['body'])[0]
                p['query_name'] = f"{p['author']}的《{p['title']}》（以“{first}”开头的那首）"
                p['query_disambiguation'] = 'author_title_and_opening_line'
    return poems


def build_rows(poems):
    train, evaluation = [], []
    for p in poems:
        base = {'capability': 'poetry', 'category': 'tang300_recitation', 'task': 'poetry',
                'poem_id': p['poem_id'], 'source_index': p['source_index'], 'author': p['author'],
                'title': p['title'], 'type': p['type'], 'group': p['poem_id'],
                'format': 'full_poem_single_paragraph', 'answer': p['body']}
        for variant, template in enumerate(TRAIN_PROMPTS):
            train.append({**base, 'id': p['poem_id']+f'-train-{variant}', 'prompt_variant': variant,
                          'messages': [{'role': 'user', 'content': template.format(poem=p['query_name'])},
                                       {'role': 'assistant', 'content': p['body']}]})
        evaluation.append({**base, 'id': p['poem_id']+'-eval-recitation',
                           'evaluation_kind': 'seen_text_memory_unseen_wording',
                           'messages': [{'role': 'user', 'content': EVAL_PROMPT.format(poem=p['query_name'])},
                                        {'role': 'assistant', 'content': p['body']}]})
    seen = {}
    for row in train + evaluation:
        question, answer = (m['content'] for m in row['messages'])
        if TASK_PREFIX.match(question) or '\n' in answer:
            raise ValueError('task label or newline-stop-incompatible body')
        if question in seen and seen[question] != answer:
            raise ValueError('ambiguous recitation prompt has conflicting bodies')
        seen[question] = answer
    return train, evaluation


def write_jsonl(path, rows):
    with path.open('x', encoding='utf-8', newline='\n') as f:
        for row in rows:
            f.write(canonical_json(row)+'\n')


def build_course(source, phrase_table, character_table, out, vocab_json=None, persona_json=None):
    out = Path(out)
    if out.exists():
        raise FileExistsError(f'refusing overwrite: {out}')
    source, phrase_table, character_table = map(Path, (source, phrase_table, character_table))
    license_path = phrase_table.parent/'OpenCC-LICENSE'
    if not license_path.is_file():
        raise FileNotFoundError('frozen OpenCC-LICENSE required')
    raw = source.read_bytes()
    source_blob = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    if source_blob != GIT_BLOB:
        raise ValueError('anthology differs from pinned complete source blob')
    converter = Converter(phrase_table, character_table)
    poems = prepare_poems(json.loads(raw.decode('utf-8-sig')), converter)
    if len(poems) != 320:
        raise ValueError('expected all 320 source entries')
    train, evaluation = build_rows(poems)
    prefix = ''
    if persona_json:
        prefix = PERSONA.format(**json.loads(Path(persona_json).read_text(encoding='utf-8-sig')))
    all_chars = {c for r in train + evaluation for m in r['messages'] for c in m['content']}
    body_chars = {c for p in poems for c in p['body']}
    vocabulary = {'status': 'not_audited', 'never_filter_oov': True}
    if vocab_json:
        old_vocab = json.loads(Path(vocab_json).read_text(encoding='utf-8-sig'))['vocabulary']
        missing, body_missing = all_chars - set(old_vocab), body_chars - set(old_vocab)
        vocabulary.update(status='requires_append' if missing else 'covered',
                          reference_sha256=sha(vocab_json), reference_characters=len(old_vocab),
                          course_oov_unique=len(missing), course_oov_characters=''.join(sorted(missing)),
                          body_oov_unique=len(body_missing), body_oov_characters=''.join(sorted(body_missing)))
    full_lengths = [2+len(prefix)+sum(len(m['content'])+3 for m in r['messages']) for r in train + evaluation]
    duplicate_bodies = defaultdict(list)
    ambiguous_names = defaultdict(list)
    for p in poems:
        duplicate_bodies[p['body']].append(p['poem_id'])
        ambiguous_names[p['author']+'|'+p['title']].append(p['poem_id'])
    coverage = [{'poem_id': p['poem_id'], 'source_index': p['source_index'], 'title': p['title'],
                 'author': p['author'], 'type': p['type'], 'body_chars': len(p['body']),
                 'train_full_text_rows': 4, 'eval_recitation_required': True,
                 'query_disambiguation': p['query_disambiguation']} for p in poems]
    out.mkdir(parents=True)
    write_jsonl(out/'poems.jsonl', poems)
    write_jsonl(out/'train.jsonl', train)
    write_jsonl(out/'eval.recitation.jsonl', evaluation)
    (out/'coverage.json').write_text(json.dumps(coverage, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    with (out/'coverage.csv').open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(coverage[0]))
        writer.writeheader()
        writer.writerows(coverage)
    reference = out/'reference'
    reference.mkdir()
    dependencies = [source, phrase_table, character_table]
    for path in [*dependencies, license_path]:
        shutil.copyfile(path, reference/path.name)
    manifest = {'schema': 'tang300-complete-v1', 'deployment': False, 'training_performed': False,
                'training_ready': False,
                'readiness_reasons': ['new vocabulary append/initialization and context2048 integration must be prepared before training',
                                      'source edition includes documented variants and truncated title; no scholarly-edition accuracy claim',
                                      'later training must preregister full-poem exposure and recitation acceptance; this package proves coverage only'],
                'source_repository': 'https://github.com/chinese-poetry/chinese-poetry',
                'source_commit': COMMIT, 'source_git_path': SOURCE_PATH, 'source_git_blob': source_blob,
                'source_actual_sha256': sha(source), 'source_entries': len(poems),
                'unique_poem_bodies': len(duplicate_bodies),
                'coverage': {'entries_with_full_text_train': len(poems), 'train_rows': len(train),
                             'eval_recitation_rows': len(evaluation), 'all_entries_required_at_eval': True},
                'duplicates': {'body_groups': [v for v in duplicate_bodies.values() if len(v)>1],
                               'same_author_title_groups': {k:v for k,v in ambiguous_names.items() if len(v)>1}},
                'conversion': {'policy': 'longest TSPhrases match then TSCharacters; first explicit target only; no inference',
                               'tables_sha256': {p.name:sha(p) for p in (phrase_table, character_table)},
                               'ambiguous_dictionary_entries': len(converter.multiple_targets),
                               'editorial_policy': 'source parenthetical variant notes removed explicitly from recited main text; raw/converted notes and original paragraph boundaries preserved',
                               'entries_with_editorial_notes': sum(bool(p['editorial_notes']) for p in poems),
                               'editorial_note_count': sum(len(p['editorial_notes']) for p in poems),
                               'normalized_entries': [p['poem_id'] for p in poems if p['normalizations']],
                               'flagged_entries': [{'poem_id':p['poem_id'],'title':p['title'],'flags':p['editorial_flags']} for p in poems if p['editorial_flags']]},
                'licenses': {'opencc': {'file':'reference/OpenCC-LICENSE','sha256':sha(license_path),'license':'Apache-2.0'},
                             'anthology_repository': 'upstream repository license not supplied in source snapshot; no license grant inferred'},
                'vocabulary': vocabulary, 'required_context': 2048,
                'sequence_lengths': {'max_including_persona_labels_bos_eos': max(full_lengths),
                                     'persona_chars':len(prefix), 'persona_applied':bool(persona_json),
                                     'context1024_incompatible_rows':sum(n>1024 for n in full_lengths)},
                'content_tokens': {'train':sum(len(m['content']) for r in train for m in r['messages']),
                                   'unique_poem_body_chars':sum(len(body) for body in duplicate_bodies),
                                   'all_entry_body_chars':sum(p['body_chars'] for p in poems),
                                   'max_source_body_chars':max(p['source_body_chars'] for p in poems),
                                   'max_recited_body_chars':max(p['body_chars'] for p in poems)},
                'evaluation_identity': 'all320 texts are trained; distinct prompt wording only; memory/instruction evaluation, never unseen-poem or blind-test claim',
                'prompt_contract': 'all user questions natural and untagged; full recitation body is one paragraph to permit newline stopping',
                'planned_exposure': '4 unique training prompts per source entry, not a training-run exposure authorization',
                'builder_sha256':sha(__file__)}
    manifest['files'] = {str(p.relative_to(out)).replace('\\','/'): {'sha256':sha(p),'bytes':p.stat().st_size}
                         for p in sorted(out.rglob('*')) if p.is_file()}
    (out/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, default=Path('data/elementary-comprehensive-sources-v1'))
    parser.add_argument('--out', type=Path, default=Path('data/tang300-complete-v1'))
    parser.add_argument('--vocab-json', type=Path, default=Path('out/units-contract-20m-20261203/reference/run1-vocab.json'))
    parser.add_argument('--persona-json', type=Path, default=Path('out/units-contract-20m-20261203/reference/persona.json'))
    args = parser.parse_args()
    result = build_course(args.source_root/'tangshisanbaishou.traditional.json', args.source_root/'TSPhrases.txt',
                          args.source_root/'TSCharacters.txt', args.out, args.vocab_json, args.persona_json)
    print(json.dumps({k:result[k] for k in ('source_entries','unique_poem_bodies','coverage','vocabulary','sequence_lengths','content_tokens','training_ready')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
