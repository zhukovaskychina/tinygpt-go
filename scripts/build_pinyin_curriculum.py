#!/usr/bin/env python3
"""Controlled initial/final tasks from previously audited source readings.

Candidate only. It is not an official primary-school character list, a unique
pronunciation assertion, new character knowledge, or an unseen-fact test.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import unicodedata

ROOT=Path(__file__).resolve().parents[1]
FACTS=ROOT/'data/character-knowledge-v1/train.jsonl'
RAW=ROOT/'data/course-expansion-sources-v1/character-facts/word.json'
FACTS_SHA='ff3f68e3ec1a13ff328d2345ca695fad531147724e098ca9d24e8319376a993b'
RAW_SHA='8ae3453eacc5b0f3fdfba47eac8bb686cd73914d278e8b851ae6ef81082f80e7'
INITIALS=('zh','ch','sh','b','p','m','f','d','t','n','l','g','k','h','j','q','x','r','z','c','s')
FINALS={'a','o','e','ai','ei','ao','ou','an','en','ang','eng','ong','ia','ie','iao','iu','ian','in','iang','ing','iong','ua','uo','uai','ui','uan','un','uang','ueng','u','ü','üe','üan','ün','i'}
TONES='\u0304\u0301\u030c\u0300'


def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read_jsonl(p):return [json.loads(line) for line in Path(p).read_text(encoding='utf-8').splitlines()]


def parse_reading(reading):
    decomposed=unicodedata.normalize('NFD',reading)
    if sum(c in TONES for c in decomposed)!=1:return None,'tone_missing_or_multiple'
    plain=unicodedata.normalize('NFC',''.join(c for c in decomposed if c not in TONES))
    initial=next((i for i in INITIALS if plain.startswith(i)),None)
    if initial is None:return None,'zero_initial_y_w_special'
    final=plain[len(initial):]
    if initial in {'j','q','x'} and final.startswith('u'):return None,'j_q_x_umlaut_orthography'
    if initial in {'z','c','s','zh','ch','sh','r'} and final=='i':return None,'apical_i'
    if final not in FINALS:return None,'uncertain_final'
    return (initial,final),None


def build_rows(source,source_sha,raw_sha):
    candidates=[]; excluded=[]
    for src in source:
        if src['category']!='character_pronunciation':continue
        reading=src['messages'][1]['content'][:-1]
        parts,reason=parse_reading(reading)
        if reason:
            excluded.append(dict(source_fact_id=src['id'],character=src['character'],reading=reading,reason=reason));continue
        char=src['character']; initial,final=parts
        for op,target,label in [('initial',initial,'声母'),('final',final,'韵母')]:
            answer=target+'。';question=f'字典为“{char}”列出这个读音“{reading}”。只分析所给拼音，它的{label}是什么？只写{label}。'
            candidates.append(dict(id=src['id']+'-analyse-'+op,source_fact_id=src['id'],
                source_document_id='character:'+char,fact_id=src['id'],character=char,
                capability='knowledge',subject='knowledge',category='pinyin_'+op,
                provided_reading=reading,answer=answer,source_facts_sha256=source_sha,raw_dictionary_sha256=raw_sha,
                source_row_sha256=hashlib.sha256(canonical(src).encode()).hexdigest(),
                source_row_hash_policy='sorted compact Unicode JSON without line ending',
                learning_objective_id=src['id']+':'+op,
                quality_status='candidate_source_exact; no official grade mapping or pronunciation uniqueness claim',
                oracle=dict(operation='parse_provided_reading',target=op,reading=reading),
                messages=[dict(role='user',content=question),dict(role='assistant',content=answer)],
                answer_spans=[dict(message_index=1,start=0,end=len(target))]))
    return candidates,excluded


def build_course(out,source=FACTS,raw=RAW):
    out=Path(out)
    if out.exists():raise FileExistsError(f'refusing frozen existing output: {out}')
    if sha(source)!=FACTS_SHA or sha(raw)!=RAW_SHA:raise ValueError('audited source SHA mismatch')
    rows,excluded=build_rows(read_jsonl(source),sha(source),sha(raw))
    ids=set(); questions=set()
    for r in rows:
        if r['id'] in ids or r['messages'][0]['content'] in questions:raise ValueError('duplicate task row')
        ids.add(r['id']);questions.add(r['messages'][0]['content'])
        if any(c in m['content'] for m in r['messages'] for c in '\r\n'):raise ValueError('invalid Go message newline')
    out.mkdir(parents=True)
    for filename,items in [('train.candidate.jsonl',rows),('excluded.jsonl',excluded)]:
        with (out/filename).open('x',encoding='utf-8',newline='\n') as f:
            for item in items:f.write(canonical(item)+'\n')
    from train_comprehensive_course import persona_prefix,encode_dialog
    persona_path=ROOT/'data/reasoning-cohort-balance/v1/persona.json'
    prefix=persona_prefix(json.loads(persona_path.read_text(encoding='utf-8')))
    chars=set(prefix+'问：答：\n');chars.update(c for r in rows for m in r['messages'] for c in m['content'])
    encoder={c:i+2 for i,c in enumerate(sorted(chars))}; supervised=0;maxlen=0
    for r in rows:
        ids,mask,_,_=encode_dialog(r,encoder,prefix);supervised+=sum(mask);maxlen=max(maxlen,len(ids))
    report=dict(schema='pinyin-balanced-candidate-v1',deployment=False,training_performed=False,training_ready=False,
                rows=len(rows),unique_characters=len({r['character'] for r in rows}),
                unique_source_facts=len({r['fact_id'] for r in rows}),
                categories=Counter(r['category'] for r in rows),excluded=Counter(r['reason'] for r in excluded),
                content_characters=sum(len(m['content']) for r in rows for m in r['messages']),
                supervised_tokens_including_newline_and_eos=supervised,max_encoded_tokens_with_persona=maxlen,
                candidate_alone_knowledge_quota24_steps=[math.ceil(len(rows)/24),2*len(rows)//24],
                hypothetical_combined_knowledge_rows=11052+2119+len(rows),
                hypothetical_combined_steps=[math.ceil((11052+2119+len(rows))/24),2*(11052+2119+len(rows))//24],
                combination_note='2119 teacher rows are pending review; no combined formal source has been produced or approved.',
                applicability='Existing student vocabulary; not an official primary-school/common-character list. Root must review age/scope and choose actual rows.',
                phonetics_policy='One supplied dictionary reading only; no zero/y/w, apical-i, j/q/x+u ambiguity, missing/multiple tone. iu/ui/un use written school-pinyin forms, not expanded iou/uei/uen.',
                memory_scope='Multiple tasks share each existing pronunciation fact; not new facts or unseen-character generalization.',
                source_facts=dict(path=str(source),sha256=sha(source)),raw_dictionary=dict(path=str(raw),sha256=sha(raw)),
                persona=dict(path=str(persona_path),sha256=sha(persona_path)),builder_sha256=sha(__file__),
                files={p.name:dict(sha256=sha(p),bytes=p.stat().st_size) for p in out.iterdir()})
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=ROOT/'data/pinyin-balanced-candidate-v1')
    a=ap.parse_args();print(json.dumps(build_course(a.out),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
