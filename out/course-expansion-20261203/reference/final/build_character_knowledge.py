"""Character-level factual lookup supplement, not dictionary definition copying."""
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def make_rows(raw,allowed):
    groups=defaultdict(list);rows=[];reject=Counter()
    for r in raw:
        word=r.get('word','')
        if len(word)!=1 or word not in allowed or not '\u4e00'<=word<='\u9fff':
            reject['outside_existing_character_vocabulary']+=1;continue
        groups[word].append(r)
    for word,entries in groups.items():
        if len(entries)>1:reject['duplicate_character_source_entries']+=len(entries)-1
        strokes_set={r.get('strokes','') for r in entries};radical_set={r.get('radicals','') for r in entries}
        pinyin_set={r.get('pinyin','').replace('ɡ','g') for r in entries}
        strokes=next(iter(strokes_set)) if len(strokes_set)==1 else ''
        radical=next(iter(radical_set)) if len(radical_set)==1 else ''
        pinyin=next(iter(pinyin_set)) if len(pinyin_set)==1 else ''
        if len(strokes_set)>1:reject['conflicting_stroke_fields']+=1
        if len(radical_set)>1:reject['conflicting_radical_fields']+=1
        values=[]
        if strokes.isdecimal() and 1<=int(strokes)<=64:values.append(('strokes',f'“{word}”字一共有几画？',f'{int(strokes)}画。'))
        if 1<=len(radical)<=2 and not any(c.isspace() for c in radical):values.append(('radical',f'“{word}”字的部首是什么？',radical+'。'))
        # This old dictionary often lists only one of a polyphone's readings.
        # Do not turn it into an exhaustive/common-modern pronunciation claim.
        if not any('另见' in r.get('explanation','')+r.get('more','') for r in entries) and re.fullmatch('[a-zāáǎàōóǒòēéěèīíǐìūúǔùǖǘǚǜüńňǹḿê]+',pinyin):
            values.append(('pronunciation',f'请给出“{word}”字的一种字典读音。',pinyin+'。'))
        else:reject['pronunciation_uncertain_or_multiple_readings']+=1
        for kind,q,a in values:
            key=f'character:{word}:{kind}'
            rows.append({'id':key,'document_id':key,'capability':'knowledge','subject':'knowledge','category':'character_'+kind,
                         'character':word,'split':'train','source':'pwxcoo/chinese-xinhua pinned fact fields',
                         'quality_status':'source_factual_fields; no complete expert audit; pronunciation not exhaustive',
                         'messages':[{'role':'user','content':q},{'role':'assistant','content':a}]})
    return rows,reject


def build(source=Path('data/course-expansion-sources-v1/character-facts/word.json'),out=Path('data/character-knowledge-v1')):
    if out.exists():raise FileExistsError(out)
    vocab_path=Path('out/units-contract-20m-20261203/reference/run1-vocab.json')
    vocab=json.loads(vocab_path.read_text(encoding='utf-8-sig'))['vocabulary']
    rows,reject=make_rows(json.loads(source.read_text(encoding='utf-8-sig')),set(vocab))
    expected={'人':2,'口':3,'木':4,'日':4,'月':4,'山':3,'水':4,'火':4,'土':3,'大':3,'小':3,'中':4}
    values={r['character']:r['messages'][-1]['content'] for r in rows if r['category']=='character_strokes'}
    for ch,count in expected.items():
        if values.get(ch)!=f'{count}画。':raise ValueError(f'fixed common-character gold mismatch: {ch}')
    out.mkdir(parents=True)
    for filename,evaluation in [('train.jsonl',False),('eval.memory.jsonl',True)]:
        with (out/filename).open('x',encoding='utf-8',newline='\n') as f:
            for r in rows:
                if evaluation:
                    r=dict(r,id=r['id']+'-memory',split='opened-dev',evaluation_kind='seen_character_fact_new_instruction_memory',
                           messages=[{'role':'user','content':'请简要回答：'+r['messages'][0]['content']},r['messages'][-1]])
                f.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    manifest={'schema':'character-knowledge-v1','facts':len(rows),'characters':len({r['character'] for r in rows}),
              'categories':dict(Counter(r['category'] for r in rows)),'content_tokens':sum(len(m['content']) for r in rows for m in r['messages']),
              'source_sha256':sha(source),'vocabulary_sha256':sha(vocab_path),'builder_sha256':sha(__file__),
              'copyright_scope':'Only character/stroke/radical/pronunciation factual attributes; no source definition/example text in messages.',
              'evaluation':'Known dictionary facts, new instructions; memory not unseen-character inference.',
              'limits':['Existing run1 vocabulary only, not a certified official3500/6500-character curriculum.',
                        'No grade mapping; old source pronunciation is a listed reading, not exhaustive/common-modern proof.',
                        'Fixed12 common stroke counts verified; remaining source fields not individually expert-certified.'],
              'training_performed':False,'training_ready':False,
              'rejections':dict(reject),'files':{p.name:sha(p) for p in out.iterdir()}}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return manifest


if __name__=='__main__':print(json.dumps(build(),ensure_ascii=False,indent=2))
