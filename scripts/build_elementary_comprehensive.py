#!/usr/bin/env python3
"""Freeze an untagged comprehensive candidate, not a training authorization.

Mandatory complete poetry/core math precede optional bounded source pools. A
temporary SQLite index bounds memory and detects global normalized conflicts.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import time

from prompt_contract import normalize_messages, validate_task_tag_free

DEFAULT_QUOTAS = {'chat':100000, 'math':150000, 'reasoning':80000, 'tools':80000, 'cot':60000}
PERSONA = '角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'
SUBJECTS = {'chat':'language_dialogue', 'math':'mathematics', 'reasoning':'reasoning',
            'tools':'tools', 'cot':'chain_of_thought', 'essay':'writing',
            'reading':'reading', 'commonsense':'knowledge', 'knowledge':'knowledge', 'poetry':'poetry'}


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def file_sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def identity(messages):
    return digest(dumps(messages)), digest(dumps(messages[:-1]))


def clean_essay_footer(text):
    """Remove only explicit counts or numeric footers after final punctuation."""
    cleaned=text;removed=[]
    patterns=(r'\s*(?:[（(]\s*)?(?:总\s*)?字数\s*[：:]\s*\d{1,5}\s*(?:个?字)?\s*(?:[）)])?\s*$',
              r'(?<=[。！？!?])\s*[（(]\s*\d{2,4}\s*(?:个?字)?\s*[）)]\s*$',
              r'(?<=[。！？!?])\s*\d{2,4}\s*(?:个?字)?\s*$')
    for _ in range(3):
        match=next((m for pattern in patterns if (m:=re.search(pattern,cleaned))),None)
        if match is None:break
        removed.append(match.group());cleaned=cleaned[:match.start()]
    ambiguous=bool(re.search(r'\d{2,5}\s*$|字数\s*[：:]',cleaned))
    return cleaned,removed,ambiguous


def reading_row(context, question, answers, source_id):
    if not answers:
        raise ValueError('reading answer absent')
    answer = answers[0]['text']
    original_start = answers[0].get('answer_start', -1)
    start = original_start
    if not answer or context[start:start+len(answer)] != answer:
        start = context.find(answer) if answer else -1
    if start < 0:
        raise ValueError('reading answer not supported by context')
    return {'id':'cmrc-'+source_id, 'source_qa_id':source_id, 'capability':'reading',
            'category':'cmrc2018_extractive',
            'gold_span':{'answer_start':start, 'original_answer_start':original_start,
                         'answer_text':answer, 'recomputed':start!=original_start},
            'messages':[{'role':'user','content':'请阅读短文并回答问题。短文：'+context+'问题：'+question},
                        {'role':'assistant','content':answer}]}


def iter_input(path, cmrc=False):
    if cmrc:
        source = json.loads(Path(path).read_text(encoding='utf-8-sig'))
        number = 0
        for article in source['data']:
            for paragraph in article['paragraphs']:
                for qa in paragraph['qas']:
                    number += 1
                    try:
                        row=reading_row(paragraph['context'], qa['question'], qa['answers'], qa['id'])
                        row['source_raw_qa_sha256']=digest(dumps(qa))
                        row['source_context_sha256']=digest(paragraph['context'])
                        yield number,row
                    except ValueError as exc:
                        yield number, {'_reject':str(exc),'source_qa_id':qa.get('id')}
    else:
        with Path(path).open(encoding='utf-8-sig') as f:
            for number, line in enumerate(f,1):
                if line.strip():
                    yield number, json.loads(line)


def valid_messages(messages):
    return (bool(messages) and len(messages)%2==0 and all(
        m.get('role')==('user' if i%2==0 else 'assistant') and
        isinstance(m.get('content'),str) and bool(m['content']) and
        '\r' not in m['content'] and '\n' not in m['content'] for i,m in enumerate(messages)))


def build_course(broad_path, poem_path, core_math_path, cmrc_train_path, eval_paths,
                 old_vocab_json, persona_json, out, seed=42, quotas=None, unit_path=None,
                 unit_limit=24000, context=2048, expected_poems=320, memory_eval_paths=()):
    out=Path(out)
    if out.exists():
        raise FileExistsError(f'refusing overwrite: {out}')
    if context<2048 or unit_limit<0:
        raise ValueError('context must be >=2048 and unit limit nonnegative')
    quotas=dict(DEFAULT_QUOTAS if quotas is None else quotas)
    prefix=PERSONA.format(**json.loads(Path(persona_json).read_text(encoding='utf-8-sig')))
    old=json.loads(Path(old_vocab_json).read_text(encoding='utf-8-sig'))['vocabulary']
    if len(old)!=len(set(old)):
        raise ValueError('old vocabulary contains duplicate character IDs')
    eval_contexts,eval_dialogues,eval_first_questions=set(),set(),set()
    eval_metadata=[]
    memory_paths={str(Path(p).resolve()) for p in memory_eval_paths}
    for path in map(Path,[*eval_paths,*memory_eval_paths]):
        cmrc=path.suffix=='.json'
        count=0
        for _,row in iter_input(path,cmrc):
            if '_reject' in row:
                continue
            messages=normalize_messages(row['messages']);dh,qh=identity(messages)
            eval_dialogues.add(dh);eval_contexts.add(qh)
            eval_first_questions.add(digest(next(m['content'] for m in messages if m['role']=='user')));count+=1
        eval_metadata.append({'path':str(path.resolve()),'sha256':file_sha(path),'rows':count,
                              'evaluation_kind':'seen_fact_memory_new_wording' if str(path.resolve()) in memory_paths else 'opened_development_or_generalization',
                              'prompt_contract':'normalize known leading task labels in ALL user turns at evaluation'})
    inputs=[('poetry',Path(poem_path),False,True),('core_math',Path(core_math_path),False,True),
            ('broad',Path(broad_path),False,False)]
    if cmrc_train_path:
        inputs.append(('cmrc_train',Path(cmrc_train_path),True,False))
    if unit_path:
        inputs.append(('units',Path(unit_path),False,False))
    # Freeze dependency identities before building; never substitute a missing
    # mandatory source or use a dev file as reading training input.
    source_metadata=[]
    for label,path,cmrc,mandatory in inputs:
        if cmrc and ('dev' in path.name.lower() or 'trial' in path.name.lower()):
            raise ValueError('reading training input must be train, never dev/trial')
        source_metadata.append({'name':label,'path':str(path.resolve()),'sha256':file_sha(path),
                                'format':'cmrc-squad-json' if cmrc else 'dialogue-jsonl','mandatory':mandatory})
    counts=Counter();tokens=Counter();rejected=defaultdict(Counter);source_seen=Counter()
    conflicts=[];started=time.monotonic();mandatory_expected=Counter();poem_ids=set();core_facts=set()
    source_selected=Counter();quality_flags=Counter()
    source_span_repairs=Counter();source_footer_cleanups=Counter();selected_transformations=Counter()
    rejected_evidence=[]
    with tempfile.TemporaryDirectory(prefix='elementary-composer-') as cache, closing(sqlite3.connect(str(Path(cache)/'course.sqlite'))) as db:
        db.execute('PRAGMA journal_mode=OFF');db.execute('PRAGMA synchronous=OFF');db.execute('PRAGMA temp_store=FILE')
        db.execute('CREATE TABLE rows (dh TEXT PRIMARY KEY,qh TEXT UNIQUE,bucket TEXT,subject TEXT,tokens INTEGER,seq INTEGER,sortkey TEXT,payload TEXT,provenance TEXT,mandatory INTEGER)')
        db.execute('CREATE TABLE blocked (qh TEXT PRIMARY KEY)')
        for source_index,(label,path,cmrc,mandatory) in enumerate(inputs):
            metadata=source_metadata[source_index]
            legacy_unit_count,legacy_unit_tokens=(db.execute("SELECT COUNT(*),COALESCE(SUM(tokens),0) FROM rows WHERE subject='units'").fetchone() if label=='units' else (0,0))
            for line_no,raw in iter_input(path,cmrc):
                source_seen[label]+=1
                if source_seen[label]%100000==0:
                    print(f'source={label} scanned={source_seen[label]} selected={sum(counts.values())} elapsed={time.monotonic()-started:.1f}s',flush=True)
                if '_reject' in raw:
                    rejected[label][raw['_reject']]+=1;continue
                if raw.get('gold_span',{}).get('recomputed'):source_span_repairs[label]+=1
                cap='math' if label=='units' else raw.get('capability')
                if cap not in SUBJECTS:
                    rejected[label]['unknown_capability']+=1;continue
                if label=='broad' and cap=='reading' and cmrc_train_path:
                    rejected[label]['replaced_by_raw_cmrc_train']+=1;continue
                bucket='units' if label=='units' else cap
                legacy_conversion=label=='broad' and cap=='math' and str(raw.get('category','')).startswith('conversions-')
                subject='units' if bucket=='units' or legacy_conversion else SUBJECTS[cap]
                if any(isinstance(message.get('content'),str) and ('\r' in message['content'] or '\n' in message['content'])
                       for message in raw.get('messages',[])):
                    reason='internal_newline_not_supported_by_go_dialog';rejected[label][reason]+=1
                    rejected_evidence.append({'reason':reason,'source_index':source_index,'source_file_sha256':metadata['sha256'],
                                              'source_line':line_no,'source_id':raw.get('id'),'source_qa_id':raw.get('source_qa_id'),
                                              'source_row_sha256':digest(dumps(raw)),
                                              'source_context_sha256':raw.get('source_context_sha256'),
                                              'source_locator_type':'qa_ordinal_in_squad_json' if cmrc else 'jsonl_physical_line',
                                              'action':'reject whole row; no whitespace replacement, truncation or OOV filtering'})
                    if mandatory:raise ValueError(f'mandatory row contains newline: {label}:{line_no}')
                    continue
                if not valid_messages(raw.get('messages')):
                    rejected[label]['invalid_messages']+=1
                    if mandatory:raise ValueError(f'invalid mandatory row: {label}:{line_no}')
                    continue
                messages=normalize_messages(raw['messages']);validate_task_tag_free(messages)
                transforms=[]
                if messages!=raw['messages']:transforms.append('remove_known_leading_task_labels_all_user_turns')
                flags=[]
                if cap=='essay':
                    for i,message in enumerate(messages):
                        if message['role']!='assistant':continue
                        cleaned,removed,ambiguous=clean_essay_footer(message['content'])
                        if removed:
                            source_footer_cleanups[label]+=1
                            transforms.append({'kind':'remove_high_confidence_essay_footer','message_index':i,
                                               'removed':removed,'original_tail':message['content'][-120:]})
                            message['content']=cleaned
                        if ambiguous:flags.append('ambiguous_numeric_essay_tail_preserved_for_review')
                    if any(not m['content'].strip() for m in messages):
                        rejected[label]['empty_after_explicit_footer_cleanup']+=1;continue
                seq=2+len(prefix)+sum(len(m['content'])+3 for m in messages)
                if seq>context:
                    rejected[label]['context_exceeds_2048_no_truncation']+=1
                    if mandatory:raise ValueError(f'mandatory row exceeds context: {label}:{line_no}:{seq}')
                    continue
                if cap=='essay' and any('�' in m['content'] or '<unk>' in m['content'] or
                        re.search(r'(.{12,80})\1{3,}',m['content']) for m in messages if m['role']=='assistant'):
                    rejected[label]['obvious_essay_loop_or_unknown_marker']+=1;continue
                dh,qh=identity(messages)
                provenance={'source_index':source_index,'source_file_sha256':metadata['sha256'],
                            'source_line':line_no,'source_id':raw.get('id'),
                            'source_locator_type':'qa_ordinal_in_squad_json' if cmrc else 'jsonl_physical_line',
                            'source_row_sha256':digest(dumps(raw)), 'transformations':transforms}
                if cmrc:
                    provenance.update(source_raw_qa_sha256=raw['source_raw_qa_sha256'],source_context_sha256=raw['source_context_sha256'],source_qa_id=raw['source_qa_id'])
                if raw.get('gold_span',{}).get('recomputed'):
                    provenance['transformations'].append('reading_answer_start_recomputed_first_exact_occurrence')
                first_question=digest(next(m['content'] for m in messages if m['role']=='user'))
                if dh in eval_dialogues or qh in eval_contexts or first_question in eval_first_questions:
                    reason=('evaluation_dialogue_overlap' if dh in eval_dialogues else
                            'evaluation_target_context_overlap' if qh in eval_contexts else 'evaluation_first_question_overlap_conservative')
                    rejected[label][reason]+=1
                    if mandatory:raise ValueError(f'mandatory/evaluation overlap: {label}:{line_no}')
                    continue
                if db.execute('SELECT 1 FROM blocked WHERE qh=?',(qh,)).fetchone():
                    rejected[label]['quarantined_target_context_conflict']+=1;continue
                existing=db.execute('SELECT dh,bucket,tokens,provenance,payload,mandatory FROM rows WHERE qh=?',(qh,)).fetchone()
                if existing:
                    if existing[0]==dh:
                        rejected[label]['duplicate_normalized_dialogue']+=1
                        if mandatory:raise ValueError('mandatory duplicate would lose source coverage')
                        continue
                    conflict={'target_context_hash':qh,'target_context_messages':messages[:-1],
                              'existing_provenance':json.loads(existing[3]),'incoming_provenance':provenance,
                              'existing_messages':json.loads(existing[4])['messages'],'incoming_messages':messages,
                              'resolution':'reject_both_optional' if not existing[5] else 'retain_verified_mandatory_reject_optional'}
                    conflicts.append(conflict);rejected[label]['target_context_conflict']+=1
                    if mandatory:raise ValueError('mandatory prompt has conflicting targets')
                    if not existing[5]:
                        db.execute('DELETE FROM rows WHERE qh=?',(qh,));db.execute('INSERT OR IGNORE INTO blocked VALUES (?)',(qh,))
                        counts[existing[1]]-=1;tokens[existing[1]]-=existing[2]
                        if label=='units' and existing[1]!='units' and json.loads(existing[4])['subject']=='units':
                            legacy_unit_count-=1;legacy_unit_tokens-=existing[2]
                        rejected['previously_selected']['target_context_conflict_removed']+=1
                    continue
                if not mandatory and bucket in quotas and counts[bucket]>=quotas[bucket]:
                    rejected[label]['quota_cap']+=1;continue
                content=sum(len(m['content']) for m in messages)
                if bucket=='units':
                    others=sum(counts.values())-counts['units']-legacy_unit_count
                    other_tokens=sum(tokens.values())-tokens['units']-legacy_unit_tokens
                    if counts['units']>=unit_limit or (counts['units']+legacy_unit_count+1)*9>others or (tokens['units']+legacy_unit_tokens+content)*9>other_tokens:
                        rejected[label]['units_count_or_10pct_share_cap']+=1;continue
                row=dict(raw,messages=messages,subject=subject,capability='math' if bucket=='units' else ('knowledge' if cap=='commonsense' else cap))
                row['id']='course-'+dh;provenance['id']=row['id']
                row['source_corpus_index']=source_index
                if 'question' in row:row['question']=messages[0]['content']
                if cap=='essay' and row.get('answer')==raw['messages'][-1]['content']:row['answer']=messages[-1]['content']
                if flags:row['preparation_quality_flags']=flags
                db.execute('INSERT INTO rows VALUES (?,?,?,?,?,?,?,?,?,?)',
                           (dh,qh,bucket,subject,content,seq,digest(f'{seed}:{dh}'),dumps(row),dumps(provenance),int(mandatory)))
                counts[bucket]+=1;tokens[bucket]+=content
                if mandatory:
                    mandatory_expected[label]+=1
                    if label=='poetry':poem_ids.add(raw['poem_id'])
                    if label=='core_math':core_facts.add(raw.get('core_fact',messages[0]['content']))
            db.commit()
            metadata.update(rows_scanned=source_seen[label],rejections=dict(rejected[label]),
                            scanned_reading_span_repairs=source_span_repairs[label],
                            scanned_essay_footer_cleanups=source_footer_cleanups[label])
            print(f'finished_source={label} scanned={source_seen[label]} selected={sum(counts.values())} elapsed={time.monotonic()-started:.1f}s',flush=True)
        if len(poem_ids)!=expected_poems or mandatory_expected['poetry']!=source_seen['poetry'] or mandatory_expected['core_math']!=source_seen['core_math']:
            raise ValueError('mandatory complete poetry/core math coverage failed')
        actual_poems=Counter();actual_core=set();subjects=defaultdict(lambda:{'rows':0,'content_tokens':0,'categories':Counter(),'topics':Counter()})
        chars=set(prefix+'问：答：\n');max_seq=0;max_user=0;max_assistant=0;normalization_count=0
        out.mkdir(parents=True)
        with (out/'train.jsonl').open('x',encoding='utf-8',newline='\n') as data,(out/'provenance.jsonl').open('x',encoding='utf-8',newline='\n') as origins:
            for payload,provenance,seq,content in db.execute('SELECT payload,provenance,seq,tokens FROM rows ORDER BY sortkey,dh'):
                row=json.loads(payload);prov=json.loads(provenance);messages=row['messages']
                source_selected[prov['source_index']]+=1
                selected_transformations.update(t if isinstance(t,str) else t['kind'] for t in prov['transformations'])
                quality_flags.update(row.get('preparation_quality_flags',[]))
                validate_task_tag_free(messages)
                data.write(payload+'\n');origins.write(provenance+'\n')
                s=subjects[row['subject']];s['rows']+=1;s['content_tokens']+=content
                s['categories'][str(row.get('category',row.get('task',row['subject'])))]+=1
                s['topics'][str(row.get('topic',row.get('operation',row.get('difficulty','unspecified'))))]+=1
                for m in messages:
                    chars.update(m['content'])
                    if m['role']=='user':max_user=max(max_user,len(m['content']))
                    else:max_assistant=max(max_assistant,len(m['content']))
                max_seq=max(max_seq,seq);normalization_count+=bool(prov['transformations'])
                if row['subject']=='poetry':actual_poems[row['poem_id']]+=1
                if prov['source_index']==1:actual_core.add(row.get('core_fact',messages[0]['content']))
        if set(actual_poems)!=poem_ids or actual_core!=core_facts:
            raise ValueError('mandatory facts/poems lost after selection')
    total_rows=sum(s['rows'] for s in subjects.values());total_tokens=sum(s['content_tokens'] for s in subjects.values())
    for s in subjects.values():
        s['row_share']=s['rows']/total_rows;s['content_token_share']=s['content_tokens']/total_tokens
        s['categories']=dict(sorted(s['categories'].items()));s['topics']=dict(sorted(s['topics'].items()))
    for index,metadata in enumerate(source_metadata):metadata['selected_rows_after_global_conflict_resolution']=source_selected[index]
    if 'units' in subjects and max(subjects['units']['row_share'],subjects['units']['content_token_share'])>.1:
        raise ValueError('units share exceeds 10 percent')
    appended=''.join(sorted(chars-set(old)));vocabulary=old+appended
    vocab_report={'vocabulary':vocabulary,'old_vocabulary_sha256':file_sha(old_vocab_json),
                  'old_characters':len(old),'new_characters':len(vocabulary),'appended_characters':appended,
                  'appended_count':len(appended),'old_character_ids_preserved':True,'first_appended_token_id':len(old)+2,
                  'required_context':context,'model_weights_updated':False}
    (out/'vocabulary.json').write_text(json.dumps(vocab_report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'vocabulary.txt').write_text(vocabulary,encoding='utf-8')
    with (out/'conflicts.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for conflict in conflicts:f.write(dumps(conflict)+'\n')
    with (out/'rejected-rows.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for record in rejected_evidence:f.write(dumps(record)+'\n')
    roster={'subjects':dict(subjects),'poem_ids':sorted(actual_poems),'poem_prompt_counts':dict(sorted(actual_poems.items())),
            'core_facts':sorted(core_facts),'core_fact_count':len(core_facts)}
    (out/'roster.json').write_text(json.dumps(roster,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    manifest={'schema':'elementary-comprehensive-v3','deployment':False,'training_performed':False,'seed':seed,
              'readiness':{'candidate_dataset_frozen':True,'training_ready':False,
                           'gaps':['append-only vocabulary/model embedding and context2048 initialization not performed',
                                   'selected knowledge source is thin; not a verified full primary-school knowledge curriculum',
                                   'CMRC reading is extractive general-domain data, not verified grade1-6 textbook coverage',
                                   'writing source lacks per-row verified grade metadata; upstream BNU audit has G01-G05 but no verified G06',
                                   'uniform corpus rows dilute core arithmetic; later require explicit basic/carry-borrow/multidigit/word-problem curriculum shares and absolute per-skill gates',
                                   'six-capability retention plus reading/knowledge/poetry/writing absolute quality gates remain unverified; data preparation is not an ability pass',
                                   'multi-turn history dependence, state updates/references and rolling scenario absolute acceptance remain unverified',
                                   'essay semantic quality and poem source variants need review; no proxy score certifies content quality',
                                   'mechanical same-context/multiple-final-target isolation can remove valid alternate essays/chat; writing/dialogue coverage needs semantic review before restoring references, not a proved label-error cleanup',
                                   'loss balance, 1-2 epoch exposure, all-subject sampling and absolute evaluation gates must be frozen before any training']},
              'sources':source_metadata,'evaluation_exclusions':eval_metadata,'subjects':dict(subjects),
              'rows':total_rows,'unique_dialogues':total_rows,'unique_target_contexts':total_rows,
              'unique_content_tokens':total_tokens,'content_token_definition':'sum of selected normalized user/assistant Unicode characters; excludes persona, role labels, BOS/EOS; no repeated exposure counted',
              'quotas_as_upper_bounds':quotas,'units_row_limit':unit_limit,'unit_share_limit':.1,
              'unit_inventory':{'new_contract_rows':counts['units'],'legacy_broad_conversion_rows':subjects.get('units',{}).get('rows',0)-counts['units'],
                                'share_definition':'all legacy broad conversions plus new contract units counted together for 10% row/content share; 24000 cap applies to new contract selections'},
              'rejections':{k:dict(v) for k,v in rejected.items()},'conflict_groups':len(conflicts),
              'conflict_policy':'target context = ALL normalized messages except final assistant. Reject both optional final targets for identical context; verified mandatory gold retains authority with explicit conflict log. Repeated openings with different later context are allowed.',
              'evaluation_exclusion_policy':'full normalized dialogue or target context; additionally conservative first-user-question exclusion, counted separately; repeated openings are not used as training conflict identities',
              'quality_flags':dict(quality_flags),'essay_footer_policy':'remove explicit word-count markers or 2-4 digit suffix/bracketed count after sentence punctuation; preserve uncertain numeric tails for review; all changes in provenance',
              'dialog_contract':'reject all CR/LF within any user or assistant message, matching Go EncodeDialog; original structured source paragraphs remain in external frozen source; mandatory violations fail the build',
              'rejected_row_evidence_count':len(rejected_evidence),
              'multiple_target_interpretation':'mechanical isolation only; open-ended responses may be valid multi-reference answers, not semantic contradictions or automatically bad labels',
              'shuffle':'ascending SHA256(seed:normalized dialogue hash), deterministic global interleaving',
              'tag_contract':'normalize all user turns with shared prompt_contract; preserve quoted/internal brackets and assistant text',
              'selected_rows_with_transformations':normalization_count,'selected_transformation_counts':dict(selected_transformations),
              'vocabulary':{k:v for k,v in vocab_report.items() if k!='vocabulary'},
              'max_encoded_sequence':max_seq,'max_user_chars':max_user,'max_assistant_chars':max_assistant,
              'required_context':context,'mandatory_coverage':{'poetry_entries':len(actual_poems),'poetry_rows':sum(actual_poems.values()),
                                                               'core_rows':mandatory_expected['core_math'],'core_facts':len(core_facts)},
              'core_math_exposure':{'rows':mandatory_expected['core_math'],'unique_facts':len(core_facts),
                                    'total_row_share':mandatory_expected['core_math']/total_rows,
                                    'mathematics_row_share':mandatory_expected['core_math']/(subjects['mathematics']['rows']+subjects.get('units',{}).get('rows',0)),
                                    'non_unit_mathematics_row_share':mandatory_expected['core_math']/subjects['mathematics']['rows'],
                                    'other_mathematics_rows':subjects['mathematics']['rows']-mandatory_expected['core_math'],
                                    'planned_training_exposure':'not assigned; direct+trace source rows give two supervised prompts per fact per full uniform corpus pass; this does not certify adequate learning exposure'},
              'planned_exposure':'preparation only; no automatic training/oversampling. Mandatory poetry has four source prompts per entry; later run must report actual poem/fact exposure.',
              'builder_sha256':file_sha(__file__),'prompt_contract_sha256':file_sha(Path(__file__).with_name('prompt_contract.py')),
              'persona_sha256':file_sha(persona_json)}
    if total_tokens<40000000:
        manifest['readiness']['gaps'].append(f'candidate unique content is {total_tokens} characters, below the repository 40M-60M scale for ~20M parameters; no automatic expansion or training authorized')
    manifest['files']={p.name:{'sha256':file_sha(p),'bytes':p.stat().st_size} for p in sorted(out.iterdir()) if p.is_file()}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'frozen rows={total_rows} content_tokens={total_tokens} appended_chars={len(appended)} elapsed={time.monotonic()-started:.1f}s',flush=True)
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,default=Path('D:/workspaces/GolandProjects/tinygpt-go'))
    parser.add_argument('--out',type=Path,default=Path('data/elementary-comprehensive-v3'))
    parser.add_argument('--seed',type=int,default=42)
    args=parser.parse_args();root=args.source_root;ref=Path('out/units-contract-20m-20261203/reference')
    eval_paths=[root/'data/generalization-7m/v1'/f'{c}.generalization.jsonl' for c in ('math','reasoning','chat','essay','tools','cot')]
    eval_paths.extend(root/'data/external/cmrc2018'/f'cmrc2018_{s}.json' for s in ('dev','trial'))
    report=build_course(root/'data/twohour-chain-notags-v1/train.jsonl','data/tang300-complete-v1/train.jsonl',
                        'data/elementary-core-math-v1/train.jsonl',root/'data/external/cmrc2018/cmrc2018_train.json',
                        eval_paths,ref/'run1-vocab.json',ref/'persona.json',args.out,args.seed,
                        unit_path='data/units-contract-v2/train.jsonl',
                        memory_eval_paths=['data/tang300-complete-v1/eval.recitation.jsonl','data/elementary-core-math-v1/eval.basic-memory.jsonl'])
    print(json.dumps({'rows':report['rows'],'subjects':report['subjects'],'readiness':report['readiness']},ensure_ascii=False))


if __name__=='__main__':main()
