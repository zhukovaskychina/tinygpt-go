"""One streaming integrity audit of frozen comprehensive v3; no model execution."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import sys
sys.path.insert(0, 'scripts')
from prompt_contract import has_task_label

root=Path('data/elementary-comprehensive-v3')
m=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
v=json.loads((root/'vocabulary.json').read_text(encoding='utf-8'))['vocabulary']
old=json.loads(Path('out/units-contract-20m-20261203/reference/run1-vocab.json').read_text(encoding='utf-8-sig'))['vocabulary']
assert v.startswith(old)
vset=set(v)
persona=json.loads(Path('out/units-contract-20m-20261203/reference/persona.json').read_text(encoding='utf-8-sig'))
prefix='角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'.format(**persona)
chars=set(prefix+'问：答：\n')
raw=json.loads(Path('D:/workspaces/GolandProjects/tinygpt-go/data/external/cmrc2018/cmrc2018_train.json').read_text(encoding='utf-8'))
qas={q['id']:(p['context'],q) for a in raw['data'] for p in a['paragraphs'] for q in p['qas']}
rejected=[json.loads(s) for s in (root/'rejected-rows.jsonl').read_text(encoding='utf-8').splitlines()]
excluded_qas={r['source_qa_id'] for r in rejected if r.get('source_qa_id')}
poem_gold={p['poem_id']:p['body'] for p in map(json.loads,Path('data/tang300-complete-v1/poems.jsonl').read_text(encoding='utf-8').splitlines())}
core_gold={(r['core_fact'],r['format']):r['messages'][-1]['content'] for r in map(json.loads,Path('data/elementary-core-math-v1/train.jsonl').read_text(encoding='utf-8').splitlines())}
seen=set();contexts=set();counts=Counter();tokens=Counter();poems=Counter();core=set();qaids=set();flags=Counter();maxseq=0;total=0
def encoded(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
for line in (root/'train.jsonl').open(encoding='utf-8'):
    r=json.loads(line);messages=r['messages'];total+=1
    assert not any(has_task_label(z['content']) for z in messages if z['role']=='user')
    assert all('\r' not in z['content'] and '\n' not in z['content'] for z in messages)
    for z in messages:
        assert set(z['content'])<=vset
        chars.update(z['content'])
    dh=hashlib.sha256(encoded(messages)).digest();assert dh not in seen;seen.add(dh)
    ch=hashlib.sha256(encoded(messages[:-1])).digest();assert ch not in contexts;contexts.add(ch)
    seq=2+len(prefix)+sum(len(z['content'])+3 for z in messages);assert seq<=2048;maxseq=max(maxseq,seq)
    counts[r['subject']]+=1;tokens[r['subject']]+=sum(len(z['content']) for z in messages)
    flags.update(r.get('preparation_quality_flags',[]))
    if r['subject']=='poetry':
        poems[r['poem_id']]+=1
        assert messages[-1]['content']==poem_gold[r['poem_id']]
    if r.get('category')=='elementary_core_math':
        key=(r['core_fact'],r['format']);assert key not in core;core.add(key)
        assert messages[-1]['content']==core_gold[key]
    if r['subject']=='reading':
        qid=r['source_qa_id'];assert qid not in qaids;qaids.add(qid);context,qa=qas[qid]
        assert messages[0]['content']=='请阅读短文并回答问题。短文：'+context+'问题：'+qa['question']
        answer=messages[-1]['content'];span=r['gold_span'];assert context[span['answer_start']:span['answer_start']+len(answer)]==answer
    if r['subject']=='writing':assert not messages[-1]['content'].endswith(('总','（总','(总'))
assert total==m['rows'] and sum(tokens.values())==m['unique_content_tokens']
assert len(poems)==320 and set(poems.values())=={4} and core==set(core_gold)
assert qaids==set(qas)-excluded_qas and len(qaids)==10135
assert maxseq==m['max_encoded_sequence'] and set(v)==set(old)|chars
assert flags==Counter(m['quality_flags'])
for key,s in m['subjects'].items():assert counts[key]==s['rows'] and tokens[key]==s['content_tokens']
assert counts['units']/total<=.1 and tokens['units']/sum(tokens.values())<=.1
for name,record in m['files'].items():
    with (root/name).open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==record['sha256']
snapshot=Path('out/elementary-comprehensive-20261203/reference/final-v3')
for name,key in (('build_elementary_comprehensive.py','builder_sha256'),('prompt_contract.py','prompt_contract_sha256')):
    assert hashlib.sha256((snapshot/name).read_bytes()).hexdigest()==m[key]
freeze=json.loads((snapshot/'source-dependency-freeze.json').read_text(encoding='utf-8'))
for path,want in freeze['inputs'].items():
    with Path(path).open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==want
result={'status':'integrity_pass','candidate':str(root),'rows':total,'unique_content_tokens':sum(tokens.values()),
        'subjects':dict(counts),'max_encoded_sequence':maxseq,'poetry_entries':len(poems),'poetry_rows':sum(poems.values()),
        'core_rows':len(core),'core_facts':len({k[0] for k in core}),'reading_unique_qa_ids':len(qaids),
        'excluded_newline_qa_ids':sorted(excluded_qas),'appended_characters':len(v)-len(old),'old_ids_preserved':True,
        'all_generated_file_hashes_match':True,'frozen_source_dependency_hashes_match':True,
        'deployment':False,'training_performed':False,'training_ready':False,
        'scope':'Structural/source/coverage integrity only; semantic quality and comprehensive primary-school coverage remain unverified.'}
out=Path('out/elementary-comprehensive-20261203/final-v3-integrity-audit.json')
with out.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
print(json.dumps(result,ensure_ascii=False))
