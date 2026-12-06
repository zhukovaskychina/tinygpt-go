"""Verify source binding and mechanical constraints only; does not approve query semantics."""
import collections,hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
def sha(v):return hashlib.sha256(v.encode('utf-8') if isinstance(v,str) else v).hexdigest()
def can(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def rows(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
def main():
    m=json.loads((HERE/'manifest.json').read_text(encoding='utf-8'))
    for name,digest in m['outputs'].items():assert sha((HERE/name).read_bytes())==digest,name
    plan=ROOT/m['source_plan'];assert sha(plan.read_bytes())==m['source_input_sha256']
    source=rows(plan);a=rows(HERE/'queries.actual337.candidate.jsonl');q=rows(HERE/'query-variants.actual674.candidate.jsonl')
    assert len(a)==len({d['original_work_id'] for d in a})==337
    assert len(q)==len({d['query_id'] for d in q})==674
    assert [d['sequence'] for d in a]==list(range(1,338))
    forbidden=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf-8'))['forbidden_entities']
    labels=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'];cache={}
    for d,s in zip(a,source):
        assert d['source_full_input']==s and d['body']==s['body'] and d['title']==s['title']
        assert sha(d['body'])==d['body_sha256']
        assert not d['query_review_pass'] and d['selected_variant'] is None
        p=s['source_body'];path=ROOT/p['path']
        if str(path) not in cache:
            raw=path.read_bytes();assert sha(raw)==p['sha256'];cache[str(path)]=rows(path)
        actual=[r for r in cache[str(path)] if sha(can(r))==p['row_sha256']];assert len(actual)==1
        body=actual[0].get('body',actual[0].get('raw_text'));assert sha(''.join(body.split()))==d['body_sha256']
        assert {v['variant'] for v in d['query_variants']}=={'open_title','grounded_context'}
        for v in d['query_variants']:
            assert not v['query_review_pass'] and sha(v['final_query'])==v['final_query_sha256']
            assert not any(x in v['final_query']+d['body'] for x in labels+forbidden)
            for e in v['literal_body_evidence']:
                for h in e['occurrences']:assert d['body'][h['start']:h['end']]==e['quote']
            assert sum(t['query_id']==v['query_id'] and t['final_query']==v['final_query'] and t['body_sha256']==d['body_sha256'] for t in q)==1
    counts=collections.Counter(d['final_query_sha256'] for d in q)
    assert all(d['query_duplicate_group_size']==counts[d['final_query_sha256']] for d in q)
    for shard in m['independent_review_inputs']:assert sha((ROOT/shard['path']).read_bytes())==shard['sha256']
    print(can(dict(parents=337,query_variants=674,source_files=len(cache),source_and_query_hashes='verified',quote_offsets='verified',task_labels=0,forbidden640_hits=0,independent_query_approvals=0,semantic_match='pending independent full-body review',training_ready=False)))
if __name__=='__main__':main()
