"""Bind independently authored query verdicts to unchanged frozen prose.

No automatic semantic judgments, body editing, GPU/network or training gates.
"""
import hashlib
import json
from pathlib import Path
from datetime import datetime

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data/balanced-writing-v1/final-query-authoring337-final-v2'
OUT=ROOT/'data/balanced-writing-v1/final-query-authoring337-final-v2-independent200-v1'
FILES=['query-independent-review-'+x+'.input.jsonl' for x in ('001-050','051-100','101-150','151-200')]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def textsha(v):return hashlib.sha256(v.encode()).hexdigest()
def rows(path):return list(map(json.loads,path.read_text(encoding='utf8').splitlines()))
def write(path,value):
    with path.open('x',encoding='utf8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')

def prepare():
    manifest=json.loads((SOURCE/'manifest.json').read_text(encoding='utf8'))
    assert sha(SOURCE/'queries.actual337.candidate.jsonl')=='d37e623620f2915bf665a5b817a000edddd6cd4083b251841c3a04790cd7fa9c'
    allrows=[];files={};bodyfiles={};rowmatches=0
    for name in FILES:
        path=SOURCE/name;assert sha(path)==manifest['outputs'][name];files[name]=sha(path);allrows+=rows(path)
    assert len(allrows)==200 and [r['sequence'] for r in allrows]==list(range(1,201))
    for r in allrows:
        assert textsha(r['body'])==r['body_sha256'] and r['body']==r['source_full_input']['body'] and digest(r['source_full_input'])==r['source_full_input_sha256']
        desc=r['source_full_input']['source_body'];path=ROOT/desc['path']
        if desc['path'] not in bodyfiles:
            assert sha(path)==desc['sha256'];bodyfiles[desc['path']]=dict(sha256=sha(path),rows={digest(v):v for v in rows(path)})
        actual=bodyfiles[desc['path']]['rows'][desc['row_sha256']]
        # Source schema varies across teacher bodies, source joins and edits.
        assert r['body'] in [actual.get(k) for k in ('body','actual_body','edited_body','text','content')],list(actual)
        rowmatches+=1
        assert {v['variant'] for v in r['query_variants']}=={'open_title','grounded_context'}
        for v in r['query_variants']:assert textsha(v['final_query'])==v['final_query_sha256']
    OUT.mkdir(parents=True,exist_ok=False)
    write(OUT/'input-binding.json',dict(frozen_at=datetime.now().astimezone().isoformat(timespec='seconds'),manifest_sha256=sha(SOURCE/'manifest.json'),actual337_sha256=sha(SOURCE/'queries.actual337.candidate.jsonl'),review_inputs=files,source_body_files={k:{'sha256':v['sha256']} for k,v in bodyfiles.items()},source_body_rows_exactly_bound=rowmatches,parents=200,variants=400,scope='independent query fit review only; not a new body author/review certification',reviewer='Codex comprehensive_trainer; not query author essay_scale; prior body editing does not count as independent body approval',source_text_changed=False,training_ready=False,deployment=False))
    print('bound_actual_source_body_rows='+str(rowmatches))

def save(batch,notes):
    data={r['sequence']:r for name in FILES for r in rows(SOURCE/name)};records=[]
    for i,gdec,gwhy,cdec,cwhy,quotes,gfix,cfix in notes:
        r=data[i];evidence=[]
        for quote in quotes:
            pos=r['body'].find(quote)
            if not quote or pos<0:raise ValueError(f'{i}: quote not in actual prose: {quote}')
            evidence.append(dict(quote=quote,start=pos,end=pos+len(quote)))
        verdicts=[]
        for variant,decision,reason,fix in [('open_title',gdec,gwhy,gfix),('grounded_context',cdec,cwhy,cfix)]:
            assert decision in ('accepted','minor','reject')
            v=next(x for x in r['query_variants'] if x['variant']==variant)
            verdicts.append(dict(variant=variant,query_id=v['query_id'],actual_query=v['final_query'],query_sha256=v['final_query_sha256'],decision=decision,reason=reason,suggested_local_query_edit=fix,edit_applied=False,allows_other_valid_works=True,not_unique_gold=True))
        records.append(dict(sequence=i,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds'),reviewer='independent query reviewer; not query author, expert certification or model eval',document_id=r['document_id'],parent_document_id=r['parent_document_id'],original_work_id=r['original_work_id'],grade=r['grade'],genre=r['genre'],artifact_scope=r['artifact_scope'],requested_output_form=r['requested_output_form'],title=r['title'],body=r['body'],body_sha256=r['body_sha256'],source_body=r['source_full_input']['source_body'],source_candidate_sha256=digest(r),verdicts=verdicts,evidence=evidence,body_edited=False,query_candidate_edited=False,formal_training_ready=False,deployment=False))
    (OUT/'receipts').mkdir(exist_ok=True)
    with (OUT/'receipts'/f'{batch}.jsonl').open('x',encoding='utf8') as stream:
        for r in records:stream.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    print('actual_parents_reviewed='+str(len(records))+' batch='+batch)

if __name__=='__main__':prepare()
