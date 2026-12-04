#!/usr/bin/env python3
"""Finite, source-exact poem memory curriculum; no sealed evaluation input.

All tasks derive from the same 320 taught poems. Different retrieval operations
are not new works/facts or evidence of unseen-poem generalization.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import shutil

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data/tang300-complete-v1'
DEFAULT_PERSONA=ROOT/'data/reasoning-cohort-balance/v1/persona.json'
PINNED_POEMS_SHA='868fbc5042424f4b5beda29a15da1ef61e01611d601aefd80d7c632a52ae2509'
PINNED_RECITATIONS_SHA='d556d8b07998a4eefe2558a270ee4464a12793b51a5192e4d860acaa9f096fda'


def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def row_sha(value):return hashlib.sha256(canonical(value).encode()).hexdigest()
def read_jsonl(path):return [json.loads(s) for s in Path(path).read_text(encoding='utf-8').splitlines()]


def clauses(body):
    result=re.findall(r'[^，。！？；,?!;]+[，。！？；,?!;]?',body)
    if not result or ''.join(result)!=body:raise ValueError('source punctuation cannot be split losslessly')
    return result


def oracle(poem,spec):
    op=spec['operation']
    if op=='recite':return poem['body']
    if op=='author':return poem['author']
    if op=='title':return poem['title']
    if op in ('ordinal','next','previous','missing'):
        lines=clauses(poem['body']); i=spec['target_clause_index']
        if type(i)!=int or not 0<=i<len(lines):raise ValueError('invalid clause index')
        if op=='next' and i==0:raise ValueError('first clause has no preceding cue')
        if op=='previous' and i==len(lines)-1:raise ValueError('last clause has no next cue')
        return lines[i]
    raise ValueError('unknown source oracle')


def build_rows(poems,recitations,poems_sha,recitations_sha):
    byid={p['poem_id']:p for p in poems}
    if len(poems)!=320 or len(byid)!=320 or len(recitations)!=1280:raise ValueError('complete 320 poems and 1280 original rows required')
    if len({p['body'] for p in poems})!=320:raise ValueError('duplicate poem body')
    rows=[]
    for original in recitations:
        p=byid[original['poem_id']]
        row=dict(original,source_document_id=p['poem_id'],fact_id=p['poem_id']+':full_body',
                 learning_objective_id=p['poem_id']+':recite',
                 source_poems_sha256=poems_sha,source_poem_row_sha256=row_sha(p),
                 source_recitations_sha256=recitations_sha,source_recitation_row_sha256=row_sha(original),
                 source_row_hash_policy='SHA256 of sorted compact Unicode JSON excluding line ending',
                 evaluation_kind='trained_poem_memory',oracle=dict(operation='recite'))
        rows.append(row)
    def add(p,op,question,index=None):
        spec=dict(operation=op)
        if index is not None:spec['target_clause_index']=index
        answer=oracle(p,spec); suffix=op+('' if index is None else f'-{index+1:03d}')
        fact=p['poem_id']+(':'+op if index is None else f':clause:{index}')
        row=dict(id=p['poem_id']+'-curriculum-'+suffix,capability='poetry',category='poetry_'+op,
                 task='poetry',poem_id=p['poem_id'],source_document_id=p['poem_id'],fact_id=fact,
                 learning_objective_id=p['poem_id']+':'+suffix,group=p['poem_id'],author=p['author'],
                 title=p['title'],source_poems_sha256=poems_sha,source_poem_row_sha256=row_sha(p),
                 source_entry_sha256=p['source_entry_sha256'],editorial_flags=p.get('editorial_flags',[]),
                 source_row_hash_policy='SHA256 of sorted compact Unicode JSON excluding line ending',
                 evaluation_kind='trained_poem_memory',oracle=spec,answer=answer,
                 messages=[dict(role='user',content=question),dict(role='assistant',content=answer)],
                 answer_spans=[dict(message_index=1,start=0,end=len(answer))])
        rows.append(row)
    for p in poems:
        lines=clauses(p['body']); name=p['query_name']; first=lines[0]
        add(p,'author',f'以“{first}”开头的《{p["title"]}》是谁写的？只写诗人姓名。')
        add(p,'title',f'{p["author"]}写的、以“{first}”开头的这首诗题目是什么？只写题名，不加书名号。')
        for i,line in enumerate(lines):
            add(p,'ordinal',f'{name}按逗号、句号、问号、叹号或分号分句，第{i+1}句是什么？只写这句，保留原标点。',i)
            if i:
                add(p,'next',f'{name}中，第{i}句“{lines[i-1]}”紧接着的下一句是什么？只写下一句，保留原标点。',i)
            if i+1<len(lines):
                add(p,'previous',f'{name}中，第{i+2}句“{lines[i+1]}”前面紧挨着的一句是什么？只写前一句，保留原标点。',i)
            gap=''.join(lines[:i])+'____'+''.join(lines[i+1:])
            add(p,'missing',f'请补回{name}中缺失的一整句：“{gap}”只写横线处原诗的一句，保留它的标点。',i)
    return rows


def validate_rows(rows,poems,recitations):
    byid={p['poem_id']:p for p in poems}; seen={}; ids=set(); counts=Counter()
    if [r['messages'] for r in rows[:1280]]!=[r['messages'] for r in recitations]:raise ValueError('original 1280 recitations changed')
    for r in rows:
        if r['id'] in ids:raise ValueError('duplicate row id')
        ids.add(r['id']); p=byid[r['poem_id']]; question,answer=(m['content'] for m in r['messages'])
        if not question or any(c in question+answer for c in '\r\n') or '【' in question:raise ValueError('invalid natural single-paragraph messages')
        if answer!=oracle(p,r['oracle']) or r.get('answer')!=answer:raise ValueError('source oracle mismatch')
        if question in seen and seen[question]!=answer:raise ValueError('ambiguous question')
        seen[question]=answer; counts[r['poem_id']]+=int(r['oracle']['operation']=='recite')
    if set(counts)!=set(byid) or set(counts.values())!={4}:raise ValueError('full recitation coverage changed')


def write_json(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def build_course(poems_path,recitations_path,out,persona_path=DEFAULT_PERSONA):
    out=Path(out)
    if out.exists():raise FileExistsError(f'refusing existing frozen output: {out}')
    if sha(poems_path)!=PINNED_POEMS_SHA or sha(recitations_path)!=PINNED_RECITATIONS_SHA:
        raise ValueError('source differs from pinned complete anthology/course')
    poems=read_jsonl(poems_path); old=read_jsonl(recitations_path)
    rows=build_rows(poems,old,sha(poems_path),sha(recitations_path));validate_rows(rows,poems,old)
    from train_comprehensive_course import encode_dialog,persona_prefix,FiniteQueue
    persona=json.loads(Path(persona_path).read_text(encoding='utf-8')); prefix=persona_prefix(persona)
    chars=set(prefix+'问：答：\n')
    chars.update(c for row in rows for m in row['messages'] for c in m['content'])
    vocab=''.join(sorted(chars));encoder={c:i+2 for i,c in enumerate(vocab)}
    maxlen=max(len(encode_dialog(r,encoder,prefix)[0]) for r in rows)
    if maxlen>2048:raise ValueError(f'complete course needs context>{2048}: actual={maxlen}; never truncate')
    perpoem=Counter(r['poem_id'] for r in rows); perfact=Counter(r['fact_id'] for r in rows)
    visits=1500*12; queue=FiniteQueue(len(rows),visits,20261203+5)
    actualpoem=Counter();actualfact=Counter()
    for i in queue.order:actualpoem[rows[i]['poem_id']]+=1;actualfact[rows[i]['fact_id']]+=1
    out.mkdir(parents=True)
    with (out/'train.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for row in rows:f.write(canonical(row)+'\n')
    shutil.copyfile(poems_path,out/'poems.jsonl')
    write_json(out/'exposure-plan.json',dict(seed=20261203+5,steps=1500,batch=200,quota=12,
               selected_rows=visits,per_poem=actualpoem,per_fact=actualfact,
               note='Planned only; actual trainer exposure ledger is authoritative. Multiple task rows share each poem/fact.'))
    write_json(out/'source-coverage.json',dict(training_rows_per_poem=perpoem,training_rows_per_fact=perfact,
               distinct_poems=320,distinct_facts=len(perfact),source_edition_warning='Inherits source variants and one truncated title; not a scholarly edition.'))
    write_json(out/'vocabulary.json',dict(vocabulary=vocab,policy='Required course characters; append to student vocabulary, do not replace old IDs.'))
    files={p.name:dict(sha256=sha(p),bytes=p.stat().st_size) for p in sorted(out.iterdir())}
    report=dict(schema='poetry-balanced-course-v1',deployment=False,training_performed=False,
                teacher_review_required=False,validation='source-exact mechanical oracle; no semantic/expert certification',
                source_poems=dict(path=str(poems_path),sha256=sha(poems_path)),
                source_recitations=dict(path=str(recitations_path),sha256=sha(recitations_path)),
                persona=dict(path=str(persona_path),sha256=sha(persona_path)),code_sha256=sha(__file__),
                unique_poems=320,original_recitation_rows=1280,rows=len(rows),
                unique_prompt_answer_pairs=len({(r['messages'][0]['content'],r['answer']) for r in rows}),
                distinct_learning_objectives=len({r['learning_objective_id'] for r in rows}),
                distinct_facts=len(perfact),category_distribution=Counter(r['category'] for r in rows),
                content_characters=sum(len(m['content']) for r in rows for m in r['messages']),
                max_encoded_tokens_with_persona=maxlen,required_context=2048,
                exposure_plan=dict(feasible_steps_at_batch200=[math.ceil(len(rows)/12),len(rows)*2//12],
                                   visits_at_1500_steps_batch200=visits,epochs_at_1500_steps=visits/len(rows),
                                   **{'1500_steps_feasible':len(rows)<=visits<=2*len(rows)}),
                rows_per_poem_min=min(perpoem.values()),rows_per_poem_max=max(perpoem.values()),
                rows_per_fact_min=min(perfact.values()),rows_per_fact_max=max(perfact.values()),
                all_evaluation_claims='Taught-poem memory only; 320 works, not unseen facts or poems. No sealed evaluation file opened or modified.',
                independent_review_status='program oracle and structural checks; external independent review pending',files=files)
    write_json(out/'manifest.json',report);return report


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--poems',type=Path,default=SOURCE/'poems.jsonl')
    ap.add_argument('--recitations',type=Path,default=SOURCE/'train.jsonl')
    ap.add_argument('--persona',type=Path,default=DEFAULT_PERSONA)
    ap.add_argument('--out',type=Path,default=ROOT/'data/poetry-balanced-course-v1')
    a=ap.parse_args();print(json.dumps(build_course(a.poems,a.recitations,a.out,a.persona),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
