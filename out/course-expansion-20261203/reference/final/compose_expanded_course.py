"""Interleave frozen source inventories. A candidate is not a training pass."""
import argparse
from collections import Counter,defaultdict
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import re
from prompt_contract import normalize_messages,validate_task_tag_free

PERSONA='角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'
def dumps(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(v):return hashlib.sha256(v.encode('utf-8')).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def iter_rows(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        for number,line in enumerate(stream,1):
            if line.strip():yield number,json.loads(line)


def validate_row(row):
    if row.get('split','train') not in ('train','training'):raise ValueError('non-training split in training source')
    messages=row.get('messages',[])
    if not messages or len(messages)%2:raise ValueError('odd or absent dialogue')
    for i,m in enumerate(messages):
        if m.get('role')!=('user' if i%2==0 else 'assistant'):raise ValueError('invalid role order')
        if not isinstance(m.get('content'),str) or not m['content'].strip() or any(c in m['content'] for c in '\r\n'):
            raise ValueError('empty or multiline message')


def rule_fact_key(row):
    if row.get('capability')!='math':return None
    from validate_rule_expansion import text_math
    try:d=text_math(normalize_messages(row['messages'])[0]['content'])
    except (ValueError,SyntaxError,ZeroDivisionError,TypeError):return None
    if d['kind']=='remainder':return 'DIV:'+d['fact'].removeprefix('remainder:')
    if d['kind']=='comparison':return 'COMPARE:'+':'.join(sorted(d['fact'].split(':')[1:]))
    m=re.fullmatch(r'(\d+)÷(\d+)',d['expression'])
    if m:return 'DIV:'+':'.join(m.groups())
    return d['fact']


def compose(sources,eval_sources,old_vocab,persona,out,context=2048,expected_poems=320,expected_core_facts=862,forbidden_entities=()):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    if context<2048:raise ValueError('complete anthology requires context2048')
    prefix=PERSONA.format(**json.loads(Path(persona).read_text(encoding='utf-8-sig')))
    old=json.loads(Path(old_vocab).read_text(encoding='utf-8-sig'))['vocabulary']
    assert len(old)==len(set(old))
    metadata=[{'name':name,'path':str(Path(p).resolve()),'sha256':sha(p)} for name,p in sources]
    eval_meta=[];eval_contexts=set();eval_documents=set();eval_facts=set()
    for name,path in eval_sources:
        n=0
        for _,r in iter_rows(path):
            ms=normalize_messages(r['messages']);eval_contexts.add(digest(dumps(ms[:-1])))
            if r.get('document_id'):eval_documents.add(r['document_id'])
            fact=rule_fact_key(r)
            if fact is not None:eval_facts.add(fact)
            n+=1
        eval_meta.append({'name':name,'path':str(Path(path).resolve()),'sha256':sha(path),'rows':n,'status':'opened_cases_or_frozen_data_not_model_evaluated'})
    forbidden=sorted(set(forbidden_entities));entity_pattern=re.compile('|'.join(map(re.escape,forbidden))) if forbidden else None
    counts=Counter();duplicates=0;leak_rejected=Counter();fact_rejected=Counter();name_rejected=Counter();fact_checked=Counter()
    chars=set(prefix+'问：答：\n');started=time.monotonic()
    mandatory_before=Counter();mandatory_after=Counter();poems=Counter();core=Counter();max_seq=0
    with tempfile.TemporaryDirectory(prefix='expanded-course-') as cache,closing(sqlite3.connect(str(Path(cache)/'course.sqlite'))) as db:
        db.execute('PRAGMA journal_mode=OFF');db.execute('PRAGMA synchronous=OFF');db.execute('PRAGMA temp_store=FILE')
        db.execute('CREATE TABLE rows (dh TEXT PRIMARY KEY,qh TEXT,sortkey TEXT,payload TEXT,origin TEXT)')
        db.execute('CREATE TABLE refs (qh TEXT PRIMARY KEY,n INTEGER)')
        for source_no,(name,path) in enumerate(sources):
            scanned=0
            for number,raw in iter_rows(path):
                validate_row(raw)
                messages=normalize_messages(raw['messages']);validate_task_tag_free(messages)
                sequence=2+len(prefix)+sum(len(m['content'])+3 for m in messages)
                if sequence>context:raise ValueError(f'over-context source {name}:{number}: {sequence}')
                dh=digest(dumps(messages));qh=digest(dumps(messages[:-1]))
                mandatory=bool(raw.get('poem_id') or raw.get('core_fact'))
                if mandatory:mandatory_before[dh]+=1
                if entity_pattern and any(entity_pattern.search(m['content']) for m in messages):
                    if mandatory:raise ValueError('mandatory source contains a heldout entity')
                    name_rejected[name]+=1;continue
                fact=rule_fact_key(raw)
                if fact is not None:
                    fact_checked[name]+=1
                    if fact in eval_facts:
                        if mandatory:raise ValueError('mandatory source shares a rule evaluation fact; resolve evaluation registry')
                        fact_rejected[name]+=1;continue
                if qh in eval_contexts or raw.get('document_id') in eval_documents:
                    if mandatory:raise ValueError('mandatory source/evaluation overlap')
                    leak_rejected[name]+=1;continue
                if db.execute('SELECT 1 FROM rows WHERE dh=?',(dh,)).fetchone():duplicates+=1;continue
                row=dict(raw,id='expanded-'+dh,messages=messages,source_row_id=raw.get('id'),source_index=source_no)
                row.setdefault('subject',{'chat':'language_dialogue','essay':'writing','math':'mathematics','cot':'chain_of_thought','commonsense':'knowledge'}.get(row.get('capability'),row.get('capability')))
                origin={'id':row['id'],'source_index':source_no,'source_line':number,'source_id':raw.get('id'),
                        'transformations':['strip_known_user_task_prefix'] if messages!=raw['messages'] else []}
                db.execute('INSERT INTO rows VALUES (?,?,?,?,?)',(dh,qh,digest('42:'+dh),dumps(row),dumps(origin)))
                db.execute('INSERT INTO refs VALUES (?,1) ON CONFLICT(qh) DO UPDATE SET n=n+1',(qh,))
                if mandatory:mandatory_after[dh]+=1
                if raw.get('poem_id'):poems[raw['poem_id']]+=1
                if raw.get('core_fact'):core[raw['core_fact']]+=1
                counts[name]+=1;scanned+=1;max_seq=max(max_seq,sequence)
                for m in messages:chars.update(m['content'])
                if number%100000==0:print(f'source={name} scanned={number} selected={sum(counts.values())} elapsed={time.monotonic()-started:.1f}s',flush=True)
            db.commit();print(f'completed_source={name} selected={counts[name]} elapsed={time.monotonic()-started:.1f}s',flush=True)
        if set(mandatory_before)!=set(mandatory_after) or len(poems)!=expected_poems or len(core)!=expected_core_facts:
            raise ValueError('mandatory anthology/basic-math coverage changed')
        multi_refs=db.execute('SELECT COUNT(*) FROM refs WHERE n>1').fetchone()[0]
        subjects=defaultdict(lambda:{'rows':0,'content_tokens':0,'capabilities':Counter(),'categories':Counter()})
        out.mkdir(parents=True)
        with (out/'train.candidate.jsonl').open('x',encoding='utf-8',newline='\n') as data,(out/'provenance.jsonl').open('x',encoding='utf-8',newline='\n') as provenance:
            for payload,origin in db.execute('SELECT payload,origin FROM rows ORDER BY sortkey,dh'):
                data.write(payload+'\n');provenance.write(origin+'\n');r=json.loads(payload)
                s=subjects[r['subject']];s['rows']+=1;s['content_tokens']+=sum(len(m['content']) for m in r['messages'])
                s['capabilities'][str(r.get('capability'))]+=1;s['categories'][str(r.get('category',r['subject']))]+=1
        refs=[]
        for qh,n in db.execute('SELECT qh,n FROM refs WHERE n>1 ORDER BY qh LIMIT 1000'):refs.append({'target_context_sha256':qh,'references':n})
    total=sum(s['content_tokens'] for s in subjects.values());rows=sum(s['rows'] for s in subjects.values())
    for s in subjects.values():
        s['content_share']=s['content_tokens']/total;s['row_share']=s['rows']/rows
        s['capabilities']=dict(s['capabilities']);s['categories']=dict(s['categories'])
    added=''.join(sorted(chars-set(old)));vocab={'vocabulary':old+added,'old_characters':len(old),'appended_count':len(added),
          'old_ids_preserved':True,'reference_sha256':sha(old_vocab),'weights_modified':False,'required_context':context}
    (out/'vocabulary.json').write_text(json.dumps(vocab,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'multiple-references.json').write_text(json.dumps(refs,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    manifest={'schema':'elementary-expanded-v1','training_ready':False,'training_performed':False,'deployment':False,
        'rows':rows,'unique_content_tokens':total,'content_token_definition':'user/assistant Unicode characters only; no metadata, persona or repeated training epochs',
        'sources':metadata,'source_selected':dict(counts),'evaluation_sources':eval_meta,'evaluation_overlap_rejected':dict(leak_rejected),
        'heldout_entity_guard':{'entities':forbidden,'rejected_rows_by_source':dict(name_rejected),'scope':'all message positions across all selected sources'},
        'rule_fact_guard':{'recognized_rows_by_source':dict(fact_checked),'rejected_rows_by_source':dict(fact_rejected),'eval_fact_count':len(eval_facts),
             'scope':'actual rule-expansion grammar, division/quotient/remainder operands unified and comparison operands unordered. Legacy math outside this grammar is UNVERIFIED for numeric-fact overlap; no globally blind novelty claim.'},
        'duplicate_rows':duplicates,'subjects':dict(subjects),'multiple_reference_contexts':multi_refs,
        'multiple_reference_policy':'retain distinct responses; same prompt can have valid alternate compositions/chat. Count is not a label-error claim; review needed for closed questions.',
        'mandatory_coverage':{'poetry_entries':len(poems),'poetry_rows':sum(poems.values()),'core_facts':len(core),'core_rows':sum(core.values())},
        'max_encoded_sequence':max_seq,'required_context':context,'appended_vocabulary_characters':len(added),
        'builder_sha256':sha(__file__),'prompt_contract_sha256':sha(Path(__file__).with_name('prompt_contract.py')),
        'rule_fact_oracle_sha256':sha(Path(__file__).with_name('validate_rule_expansion.py')),'persona_sha256':sha(persona),
        'shuffle':'deterministic ascending SHA256(42:dialogue SHA), globally interleaves all sources',
        'exposure':'candidate inventory, not a frozen sampling/loss recipe; report per-fact source variants separately; corpus passes must obey 1-2 epoch contract',
        'remaining_gates':['candidate size is not balanced coverage or a model capability pass',
            'source semantic/grade appropriateness and legacy unreviewed references require review',
            'expanded inventory must not force mathematics/reasoning dominance; freeze curriculum and replay exposure before training',
            'new vocabulary/position migration and output budget not implemented; no model training in this task',
            'six-capability plus writing/knowledge/poetry/state absolute model acceptance not executed']}
    manifest['files']={p.name:{'sha256':sha(p),'bytes':p.stat().st_size} for p in out.iterdir()}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'frozen rows={rows} content_tokens={total} elapsed={time.monotonic()-started:.1f}s',flush=True)
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--config',type=Path,required=True);parser.add_argument('--out',type=Path,default=Path('data/elementary-expanded-v1'))
    args=parser.parse_args();cfg=json.loads(args.config.read_text(encoding='utf-8'))
    result=compose([(r['name'],Path(r['path'])) for r in cfg['sources']],[(r['name'],Path(r['path'])) for r in cfg.get('eval_sources',[])],Path(cfg['old_vocab']),Path(cfg['persona']),args.out,forbidden_entities=cfg.get('forbidden_entities',[]))
    print(json.dumps({'rows':result['rows'],'content_tokens':result['unique_content_tokens'],'subjects':result['subjects'],'training_ready':False},ensure_ascii=False))
