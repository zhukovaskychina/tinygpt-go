"""Finite spelling/whole-syllable candidates, not a complete pinyin course.

No disputed y/w or apical-i phonetic decomposition. All inputs are supplied
readings; source characters are audit metadata, not claims of unique readings.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import unicodedata

from build_pinyin_curriculum import FACTS as SOURCE, FACTS_SHA, RAW, RAW_SHA, sha, canonical
from prompt_contract import assert_no_task_markers

ROOT=Path(__file__).resolve().parents[1]
WHOLE=set('zhi chi shi ri zi ci si yi wu yu ye yue yuan yin yun ying'.split())
POSITIVE='知吃时日字词四一屋鱼也月元音云英'
NEGATIVE='八米火水土花天牛女我鸭娃外碗羊用'
UMLAUT='居决捐军去缺全群许学选寻鱼月元云'
PLAIN_U='路哭树春轮努补租'
NO_WRITTEN_INITIAL='爱鹅安奥偶耳恩昂'
STANDALONE=[('i','yi','一'),('u','wu','屋'),('ü','yu','鱼'),('ia','ya','鸭'),('uo','wo','我')]
TONES='\u0304\u0301\u030c\u0300'
SAFE_WHOLE=set('zhi chi shi ri zi ci si yi wu yu ye yue yuan yin yun ying ba mi huo shui tu hua tian niu nü wo ya wa wai wan yang yong lü'.split())
SCHEME_URL='https://www.moe.gov.cn/jyb_xwfb/moe_2082/siju/yywzxxgls/ztzl_yywzgfbz/195802/t19580201_186000.html'
TEACHING_URL='https://www.edb.gov.hk/attachment/tc/curriculum-development/kla/chi-edu/resources/pth_pri/pri-school-practice/Primary%20pinyin%20teaching.pdf'


def read_rows(path):return [json.loads(x) for x in Path(path).read_text(encoding='utf-8').splitlines()]


def base_reading(reading):
    d=unicodedata.normalize('NFD',reading)
    if sum(c in TONES for c in d)!=1:raise ValueError('one explicitly toned supplied syllable required')
    return unicodedata.normalize('NFC',''.join(c for c in d if c not in TONES))


def oracle(operation,reading):
    if operation=='standalone':
        choices={a:b for a,b,_ in STANDALONE}
        if reading not in choices:raise ValueError('outside finite standalone spelling scope')
        return choices[reading]+'。'
    base=base_reading(reading)
    if operation=='whole':
        if base not in SAFE_WHOLE:raise ValueError('outside finite known syllable scope')
        return ('是' if base in WHOLE else '不是')+'整体认读音节。'
    if operation=='umlaut':
        if (base[:1] in 'jqx' and base[1:] in {'u','ue','uan','un'}) or base in {'yu','yue','yuan','yun'}:
            return '表示ü。'
        if base in {'lu','ku','shu','chun','lun','nu','bu','zu'}:return '表示u。'
        raise ValueError('outside finite u/ü orthographic scope')
    if operation=='unwritten_initial':
        if base not in {'ai','e','an','ao','ou','er','en','ang'}:raise ValueError('outside finite unwritten-initial scope')
        return '没有写声母。'
    raise ValueError('unsupported operation; no ambiguous initial/final split')


def build_rows(source):
    by={x['character']:x for x in source if x.get('category')=='character_pronunciation'}
    rows=[]
    for op,characters in [('whole',POSITIVE+NEGATIVE),('umlaut',UMLAUT+PLAIN_U),('unwritten_initial',NO_WRITTEN_INITIAL)]:
        for char in characters:
            src=by[char];reading=src['messages'][1]['content'].removesuffix('。');answer=oracle(op,reading)
            if op=='whole':q=f'只看给定拼音“{reading}”，它属于小学教学中的整体认读音节吗？'
            elif op=='umlaut':q=f'拼音“{reading}”中的字母u，按省点拼写规则对应的是u还是ü？只回答“表示u”或“表示ü”。'
            else:q=f'按《汉语拼音方案》的写法，音节“{reading}”有没有写出声母？'
            rows.append(make_row(op,reading,q,answer,src))
    for value,target,char in STANDALONE:
        q=f'韵母“{value}”前面没有声母，单独构成音节时，按《汉语拼音方案》应怎样写？不标声调。'
        rows.append(make_row('standalone',value,q,oracle('standalone',value),by[char]))
    return rows


def make_row(op,reading,question,answer,src):
    base=reading if op=='standalone' else base_reading(reading)
    objective=op+':'+base
    start,end=(0,2 if answer.startswith('不是') else 1) if op=='whole' else (2,3) if op=='umlaut' else (0,2) if op=='unwritten_initial' else (0,len(answer)-1)
    return dict(id='pinyin-foundation:'+objective,capability='knowledge',category='pinyin_'+op,
                source_document_id='character:'+src['character'],fact_id=src['id'],source_fact_id=src['id'],
                learning_objective_id=objective,provided_reading=reading,operation=op,
                source_row_sha256=hashlib.sha256(canonical(src).encode()).hexdigest(),
                source_file_sha256=FACTS_SHA,source_character_audit_only=src['character'],
                source_reading_audit_only=src['messages'][1]['content'],
                rule_fact_group=('whole-syllable-school-set' if op=='whole' else
                                 'umlaut-orthography:'+base[:1] if op=='umlaut' else
                                 'unwritten-initial-vowel-spelling' if op=='unwritten_initial' else 'standalone:'+base[:1]),
                messages=[dict(role='user',content=question),dict(role='assistant',content=answer)],
                answer_spans=[dict(message_index=1,start=start,end=end)],
                metadata=dict(training_ready=False,deployment=False,not_expert_certified=True,
                    grade_scope='primary spelling and reading candidate; no official character grade mapping',
                    not_unique_character_pronunciation_assertion=True,not_audio_pronunciation_test=True,
                    source_pronunciation_fact_is_reused=True,scheme_source=SCHEME_URL,teaching_source=TEACHING_URL))


def validate_row(row):
    # Independent reference-table check using precomposed tone translation,
    # separate from the builder's Unicode decomposition and prefix conditions.
    accents='āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ'
    plain='aaaaeeeeiiiioooouuuuüüüü'
    reading=row['provided_reading'];base=reading.translate(str.maketrans(accents,plain));op=row['operation']
    if op=='whole':
        yes='zhi chi shi ri zi ci si yi wu yu ye yue yuan yin yun ying'.split()
        expected=('是' if base in yes else '不是')+'整体认读音节。'
    elif op=='umlaut':
        yes='ju jue juan jun qu que quan qun xu xue xuan xun yu yue yuan yun'.split()
        expected='表示ü。' if base in yes else '表示u。'
    elif op=='unwritten_initial':expected='没有写声母。'
    elif op=='standalone':expected=dict(i='yi',u='wu',ü='yu',ia='ya',uo='wo')[reading]+'。'
    else:raise ValueError('unknown independent operation')
    if row['messages'][1]['content']!=expected:raise ValueError('independent answer mismatch')
    if f'“{reading}”' not in row['messages'][0]['content']:raise ValueError('question reading mismatch')
    assert_no_task_markers(row['messages'])
    if any('\n' in m['content'] or '\r' in m['content'] for m in row['messages']):raise ValueError('multiline message')
    return True


def build(out):
    if sha(SOURCE)!=FACTS_SHA or sha(RAW)!=RAW_SHA:raise ValueError('frozen character source changed')
    out=Path(out);out.mkdir(parents=True,exist_ok=False);source=read_rows(SOURCE);rows=build_rows(source)
    for r in rows:validate_row(r)
    by={x['id']:x for x in source}
    assert len({r['learning_objective_id'] for r in rows})==len(rows)
    for r in rows:assert r['source_row_sha256']==hashlib.sha256(canonical(by[r['source_fact_id']]).encode()).hexdigest()
    (out/'train.candidate.jsonl').write_text(''.join(canonical(r)+'\n' for r in rows),encoding='utf-8')
    old_exclusions=ROOT/'data/pinyin-balanced-candidate-v1/excluded.jsonl'
    excluded=read_rows(old_exclusions);covered={r['source_fact_id'] for r in rows}
    remaining=[dict(x,reason='not_selected_in_finite_pilot; old exclusion not automatically cured') for x in excluded if x['source_fact_id'] not in covered]
    (out/'remaining-old-exclusions.audit-only.jsonl').write_text(''.join(canonical(r)+'\n' for r in remaining),encoding='utf-8')
    report=dict(schema='pinyin-foundation-limited-pilot-v1',rows=len(rows),operations=dict(Counter(r['operation'] for r in rows)),
                unique_source_pronunciation_facts=len(covered),unique_rule_groups=len({r['rule_fact_group'] for r in rows}),
                prior_excluded_source_facts=len(excluded),prior_excluded_touched=len({x['source_fact_id'] for x in excluded}&covered),
                prior_excluded_not_covered=len(remaining),all_original_whole16_covered=WHOLE=={base_reading(r['provided_reading']) for r in rows if r['operation']=='whole' and r['messages'][1]['content'].startswith('是')},
                complete_foundation_claim=False,phonetic_initial_final_decomposition_performed=False,
                content_characters=sum(len(m['content']) for r in rows for m in r['messages']),
                assistant_supervised_tokens_with_newline_and_final_eos=sum(len(r['messages'][1]['content'])+2 for r in rows),
                source=dict(path=str(SOURCE),sha256=FACTS_SHA),raw_dictionary_sha256=RAW_SHA,old_exclusion_sha256=sha(old_exclusions),
                builder_sha256=sha(__file__),candidate_sha256=sha(out/'train.candidate.jsonl'),
                teaching_scope='Memory of a finite spelling/whole-syllable reference and practice applying explicit orthography; not math/reasoning rule-generalization evidence',
                training_ready=False,deployment=False,student_training_performed=False,expert_certified=False,
                limits=['23 initials is not treated as a universal current textbook contract; primary publisher 2025 research reports2024 revision21; y/w spelling taught without disputed splitting',
                        'No audio, listening, mouth shape, all syllables, contextual polyphony, light tone or sound-change competence claim',
                        '69 objectives reuse60 source reading facts and a small number of spelling rules; not69 new character facts'])
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,default=ROOT/'data/pinyin-foundation-pilot-v1/candidates-v2')
    args=ap.parse_args();print(json.dumps(build(args.out),ensure_ascii=False,indent=2))
