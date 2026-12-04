"""Read-only union of individually accepted bodies, retaining per-field evidence and parent identity."""
import collections
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
DATA = 'data/balanced-writing-v1/'
OUT = 'out/balanced-course-training-20261203/'
REGISTRY, CACHE, VARIANTS, INPUT_COUNTS = {}, {}, [], []

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def sha(value):
    return hashlib.sha256(value.encode('utf-8') if isinstance(value,str) else value).hexdigest()

def load(path):
    path = str(path).replace('\\','/')
    if path not in CACHE:
        raw = (ROOT/path).read_bytes()
        REGISTRY[path] = dict(path=path, sha256=sha(raw), bytes=len(raw))
        CACHE[path] = [json.loads(line) for line in raw.decode('utf-8').splitlines()]
    return CACHE[path]

def ref(path, row=None):
    load(path)
    answer = dict(REGISTRY[path])
    if row is not None:
        answer['row_sha256'] = sha(canonical(row))
    return answer

def accepted(row):
    return row.get('accept') is True or row.get('decision') == 'accept'

def parent(doc):
    return doc.get('original_work_id',doc.get('parent_document_id',doc.get('editorial_parent_document_id',doc['document_id'])))

def add(doc,path,review,rpath,origin,priority,context=None):
    assert accepted(review), (origin,review.get('decision'))
    assert sha(doc['body']) == doc['body_sha256'] == review['body_sha256'], (origin,doc['document_id'])
    assert doc['document_id'] == review['document_id']
    context = context or doc
    scope = review.get('artifact_scope',doc.get('artifact_scope',doc.get('intended_reviewed_scope')))
    if scope is None:
        scope = OLD82[parent(doc)]['artifact_scope']
    grade = review.get('grade',doc.get('grade'))
    assert grade == context['grade']
    VARIANTS.append(dict(original_work_id=parent(doc),document_id=doc['document_id'],
        body_sha256=doc['body_sha256'],body=doc['body'],body_raw_sha256=sha(doc.get('body_raw',doc['body'])),
        title=doc['title'],grade=grade,grade_basis=context.get('source_metadata',{}).get('grade_basis',
            'source grade preserved; see source provenance'),genre=review.get('actual_genre',doc['genre']),
        artifact_scope=scope,split=context.get('split','pending'),body_source=ref(path,doc),
        body_review=ref(rpath,review),body_review_pass=True,reviewer=review.get('reviewer'),
        origin=origin,selection_priority=priority,context_source_document_id=context.get('document_id'),
        final_query=dict(status='pending',reason='No independent current body-bound natural query receipt in this union'),
        qa=dict(status='pending'),outline=dict(status='pending'),material=dict(status='pending'),
        teaching_evidence=[],source_version_is_new_work=False,
        creative_adaptation=doc.get('creative_adaptation',doc.get('source_fidelity',doc.get('editing_scope'))),
        plot_independence=dict(status='pending',reason='Distinct source ID and body SHA do not prove independent plot'),
        final_split_frozen=False,actual_training_exposure=dict(status='not_run'),
        student_go_stop_observed=False,training_ready=False,deployment=False))
    return VARIANTS[-1]

def raw_batch(source,rpath,origin,priority=10):
    docs={d['document_id']:d for d in load(source)}
    reviews=load(rpath)
    INPUT_COUNTS.append(dict(origin=origin,reviewed=len(reviews),decisions=dict(collections.Counter(d.get('decision','accept' if d.get('accept') else 'unknown') for d in reviews))))
    for r in reviews:
        if accepted(r):add(docs[r['document_id']],source,r,rpath,origin,priority)

def bind_query(v,query,rpath,review):
    assert sha(query) == review.get('final_query_sha256',review.get('final_user_prompt_sha256',sha(query)))
    v['final_query']=dict(status='independently_reviewed',text=query,sha256=sha(query),review=ref(rpath,review))

def bind_teaching(v,doc,path,review,rpath,qa=False,outline=False,material=False):
    assert v['body_sha256']==doc['body_sha256']==review['body_sha256']
    if review.get('teaching_sha256'):
        assert doc['teaching_sha256']==review['teaching_sha256']
    v['teaching_evidence'].append(dict(source=ref(path,doc),review=ref(rpath,review)))
    for field,passed,content in [('qa',qa,doc.get('qa',[])),('outline',outline,doc.get('outline',[])),('material',material,doc.get('material_brief',''))]:
        if not content:
            v[field]=dict(status='not_applicable',content_sha256=sha(canonical(content)))
        elif passed:
            v[field]=dict(status='independently_reviewed',content_sha256=sha(canonical(content)),review=ref(rpath,review),source=ref(path,doc))

OLDPATH=DATA+'body-review-progress-snapshot-v2/reviewed-source-parent-ledger.jsonl'
OLD82={d['original_work_id']:d for d in load(OLDPATH)}
assert REGISTRY[OLDPATH]['sha256']=='1302acb10c7f804bb9430b5bf09365b825e2a8391e0b37d967d718982d45cddd'

def main():
    policy=DATA+'scope-v2/contract.json'
    raw=(ROOT/policy).read_bytes()
    assert sha(raw)=='9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd'
    REGISTRY[policy]=dict(path=policy,sha256=sha(raw),bytes=len(raw))
    # Original2; root reviewed the exact body and all teaching, finalized metadata only changed later.
    path=DATA+'independently-reviewed-v2/documents.jsonl'
    source=DATA+'body-pilot-v3/derivatives-editor-v1/documents.candidate.jsonl'
    reviewed={d['document_id']:d for d in load(source)}
    rp=OUT+'teacher-pilot-v4/edited-writing2-independent-review.jsonl'
    rr={r['document_id']:r for r in load(rp)}
    for d in load(path):
        r=rr[d['document_id']]
        assert all(d[k]==reviewed[d['document_id']][k] for k in ['body','qa','outline','material_brief'])
        v=add(d,path,r,rp,'original2-root-reviewed',10)
        bind_teaching(v,d,path,r,rp,True,True,True)
    raw_batch(DATA+'body-batch-v5/independent-audit/sample.actual.jsonl',DATA+'body-batch-v5/independent-audit/reviews.actual75.jsonl','body300-original75-accept')
    # Root32 corrections: only use the 2 later accepted versions for those exact parents.
    path=DATA+'body-batch-v5/minor32-editor-v2/bodies.candidate.jsonl'
    rp=OUT+'writing-minor32-independent-review-v1/reviews.jsonl'
    later=OUT+'writing-minor32-independent-review-v1/two-corrected-reviews.jsonl'
    rr={d['document_id']:(d,rp) for d in load(rp)}
    rr.update({d['document_id']:(d,later) for d in load(later)})
    for d in load(path):
        r,rfile=rr[d['document_id']];add(d,path,r,rfile,'body300-edited32',20)
    base=DATA+'body-batch-v5/remaining200-independent-review-inputs/'
    raw_batch(base+'legacy_review.input.actual100.jsonl',base+'legacy_review.reviews.actual.jsonl','body300-legacy100-original63')
    raw_batch(base+'comprehensive_trainer.input.actual100.jsonl',base+'comprehensive_trainer.reviews.actual.jsonl','body300-comp100-original43')
    original275={d['document_id']:d for file in [DATA+'body-batch-v5/independent-audit/sample.actual.jsonl',base+'legacy_review.input.actual100.jsonl',base+'comprehensive_trainer.input.actual100.jsonl'] for d in load(file)}
    assert len(original275)==275
    path=base+'comprehensive_trainer.edits.candidate.jsonl';rp=base+'essay_scale.edited54.reviews.jsonl'
    docs={d['document_id']:d for d in load(path)}
    for r in load(rp):
        if accepted(r):
            d=docs[r['document_id']];add(d,path,r,rp,'body300-comp54-edited41',20,original275[d['parent_document_id']])
    path=base+'essay_scale-minor13-editor-v3/bodies.candidate.jsonl';rp=OUT+'remaining13-independent-review-v1/reviews.jsonl'
    rr={d['document_id']:d for d in load(rp)}
    for d in load(path):
        r=rr[d['document_id']];v=add(d,path,r,rp,'body300-comp54-root13-final',30,original275[d['parent_document_id']])
        assert d['final_user_prompt_candidate']==r['final_user_prompt_candidate']
        bind_query(v,d['final_user_prompt_candidate'],rp,r)
    # Original BNU4 adaptations retain original parent and verified grade.
    path=DATA+'legacy-body-pilot-v1/agent-light-edits-v3/bodies.candidate.jsonl';rp=OUT+'legacy4-independent-review-v2/reviews.jsonl'
    rr={r['document_id']:r for r in load(rp)}
    context_path=DATA+'legacy-body-pilot-v1/root-reviewed-body4-v1/bodies.candidate.jsonl'
    contexts={d['document_id']:d for d in load(context_path)}
    for d in load(path):
        context=contexts[d['document_id']]
        assert context['body_sha256']==d['body_sha256']
        v=add(d,path,rr[d['document_id']],rp,'legacy4-expression-adaptation',20,context)
        v['split_provenance']=ref(context_path,context)
    # Old7B same20 versions are alternative bodies for the same parents.
    raw_batch(DATA+'body-batch-v6/plain-body-pilot20-v2-parsed/bodies.candidate.jsonl',OUT+'writing-plain20-v2-independent-review-v1/reviews.jsonl','plain20-7b-temperature07',10)
    raw_batch(DATA+'body-batch-v6/plain-body-pilot20-v3-greedy-parsed/bodies.candidate.jsonl',OUT+'writing-plain20-v3-independent-review-v1/reviews.jsonl','plain20-7b-greedy',11)
    path=DATA+'body-batch-v6/plain-body-pilot20-v3-greedy/jobs.body.jsonl'
    jobs={j['id']:j for j in load(path)}
    plain_context_path=DATA+'body-batch-v6/plain-body-pilot20-v3-greedy-parsed/bodies.candidate.jsonl'
    plain_contexts={d['document_id']:d for d in load(plain_context_path)}
    assert REGISTRY[path]['sha256']=='8b86909b7fccfd4a87d80d23080c7ed91ce8126d1d6983f2e196d3b6b57a9677'
    rp=OUT+'qwen3-writing20-independent-review-v1/reviews.initial20.before-7b-contrast.jsonl'
    qraw=OUT+'teacher-service-v2-qwen3-control/results-first20/0001_writing20_same_greedy.raw.jsonl'
    rawmap={r['job_id']:r for r in load(qraw)}
    for r in load(rp):
        j=jobs[r['job_id']];o=rawmap[r['job_id']]
        assert j['prompt']==r['prompt_actual'] and j['system']==r['system_actual']
        assert sha(canonical(j))==r['job_sha256']
        assert o['raw_text']==r['body_raw'] and sha(o['raw_text'])==r['body_sha256']
        if not accepted(r):continue
        flat=''.join(r['body_raw'].split());assert sha(flat)==r['flattened_body_sha256']
        d=dict(document_id=r['job_id'],original_work_id=j['metadata']['original_work_id'],body=flat,body_raw=r['body_raw'],body_sha256=sha(flat),grade=r['grade'],genre=r['actual_genre'],artifact_scope=r['artifact_scope'],title=j['metadata']['title'],source_metadata=j['metadata'],split=plain_contexts[r['job_id']]['split'])
        adapted=dict(r,document_id=r['job_id'],body_sha256=sha(flat))
        v=add(d,qraw,adapted,rp,'plain20-qwen3-fill-uncovered-parent-only',5)
        # Record the real raw-policy receipt, never pretend it contained the adapted flat hash.
        v['body_review']=ref(rp,r);v['body_review_hash_policy']='raw UTF8 SHA verified; flattened body SHA separately verified'
        v['body_source']=ref(qraw,o);v['parent_mapping']=dict(status='verified_same_frozen_job',job=ref(path,j),job_sha256=r['job_sha256'])
        v['split_provenance']=ref(plain_context_path,plain_contexts[r['job_id']])
    raw_batch(OUT+'writing-v7-200-parsed-v1/bodies.candidate.jsonl',OUT+'writing-v7-200-review-inputs-v1/combined-full200-review-v1/reviews.jsonl','v7-original100-accept',10)
    path=DATA+'body-batch-v7/minor80-editor-v1/bodies.candidate.jsonl';rp=DATA+'body-batch-v7/minor79-independent-essay-scale-v1/reviews.jsonl'
    qp=DATA+'body-batch-v7/minor80-natural-query-v1/queries.candidate.jsonl';qrp=DATA+'body-batch-v7/minor79-independent-essay-scale-v1/queries.reviews.jsonl'
    docs={d['document_id']:d for d in load(path)};qs={d['document_id']:d for d in load(qp)};qrs={d['document_id']:d for d in load(qrp)}
    for r in load(rp):
        if accepted(r):
            d=docs[r['document_id']];v=add(d,path,r,rp,'v7-minor79-edited75-accept',20)
            bind_query(v,qs[d['document_id']]['final_query'],qrp,qrs[d['document_id']])
    path=DATA+'body-batch-v7/minor4-root-editor-v2/bodies.candidate.jsonl';rp=DATA+'body-batch-v7/minor4-independent-essay-scale-v2/reviews.jsonl'
    rr={d['document_id']:d for d in load(rp)}
    for d in load(path):
        r=rr[d['document_id']];v=add(d,path,r,rp,'v7-root4-final',30);bind_query(v,r['final_query'],rp,r)
    # Select one body per parent before attaching teaching for that exact body.
    chosen={}
    for v in VARIANTS:
        k=v['original_work_id']
        if k not in chosen or v['selection_priority']>chosen[k]['selection_priority']:chosen[k]=v
    assert set(OLD82).issubset(chosen)
    # Attach32 derivatives using current body/teaching hashes, not stale pass flags.
    tp=DATA+'body-batch-v5/derived-teaching-editor-v3/documents.candidate.jsonl'
    oldrp=DATA+'body-batch-v5/derived-teaching-editor-v2/independent-QA-review.receipts.jsonl'
    rootrp=OUT+'writing-derived12-independent-review-v1/reviews.jsonl'
    onep=OUT+'writing-minor32-independent-review-v1/derivative-one-corrected-review.json'
    one=json.loads((ROOT/onep).read_text(encoding='utf-8'));REGISTRY[onep]=dict(path=onep,sha256=sha((ROOT/onep).read_bytes()),bytes=(ROOT/onep).stat().st_size)
    olds={r['document_id']:r for r in load(oldrp)};roots={r['document_id']:r for r in load(rootrp)}
    for d in load(tp):
        v=chosen[d['original_work_id']]
        if d['document_id']==one['document_id']:
            # bind_teaching uses ref(); register a single JSON object as one cached row.
            CACHE[onep]=[one];bind_teaching(v,d,tp,one,onep,True,True,True)
        elif d['document_id'] in roots:
            r=roots[d['document_id']];assert accepted(r);bind_teaching(v,d,tp,r,rootrp,r['qa_review_pass'],r['outline_review_pass'],r['material_review_pass'])
        else:
            r=olds[d['document_id']];assert r['decision']=='accept_original_derivatives'
            bind_teaching(v,d,tp,r,oldrp,True,r.get('reviewed_outline',False),r.get('reviewed_material',False))
    tp=DATA+'legacy-body-pilot-v1/derivative-body4-editor-v2/documents.candidate.jsonl'
    rp=OUT+'legacy3-derivative-independent-review-v1/reviews.jsonl';orrp=DATA+'legacy-body-pilot-v1/derivative-body4-editor-v2/reviews.actual.jsonl'
    rr={r['document_id']:r for r in load(rp)};orr={r['document_id']:r for r in load(orrp)}
    for d in load(tp):
        v=chosen[d['original_work_id']]
        if d['document_id'] in rr:
            r=rr[d['document_id']];bind_teaching(v,d,tp,r,rp,r['qa_review_pass'],r['outline_review_pass'],r['material_review_pass'])
        else:
            r=orr[d['document_id']];assert r['decision']=='accept_original_teaching';bind_teaching(v,d,tp,r,orrp,True,True,True)
    # Final field integrity and counts. No row here passes whole-course readiness.
    forbidpath=DATA+'plan/forbidden_entities.json';forbidden=json.loads((ROOT/forbidpath).read_text(encoding='utf-8'))
    if isinstance(forbidden,dict):forbidden=forbidden.get('forbidden_entities',forbidden.get('entities'))
    assert len(forbidden)==640
    REGISTRY[forbidpath]=dict(path=forbidpath,sha256=sha((ROOT/forbidpath).read_bytes()),bytes=(ROOT/forbidpath).stat().st_size)
    labels=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
    result=[]
    for k,v in sorted(chosen.items()):
        export_text=v['body']+v['title']+v['final_query'].get('text','')
        for evidence in v['teaching_evidence']:
            pointer=evidence['source']
            referenced=[d for d in load(pointer['path']) if sha(canonical(d))==pointer['row_sha256']]
            assert len(referenced)==1
            taught=referenced[0]
            export_text+=canonical({k:taught.get(k) for k in ['qa','outline','material_brief','final_user_prompt_candidate']})
        assert not any(s in export_text for s in forbidden+labels)
        v['final_text_and_teaching_all_positions_label_and_name_check']=True
        v['body_characters']=len(v.pop('body'))
        v['counts_as_complete_work_scope']=v['artifact_scope']!='独立描写片段/扩写素材'
        v['counts_as_higher_grade_full_composition_scope']=v['grade']>=4 and v['artifact_scope'] in ['完整叙事/描写习作','完整幻想小故事']
        v['source_parent_identity_unique_in_this_ledger']=True
        v['alternative_accepted_versions']=[dict(document_id=x['document_id'],body_sha256=x['body_sha256'],origin=x['origin'],source=x['body_source'],review=x['body_review']) for x in VARIANTS if x['original_work_id']==k and x is not v]
        v['formal_training_ready_reason']='Whole-course freeze, plot independence, final split and exposure gates pending; field approvals are not6000-ready'
        result.append(v)
    summary=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),parents=len(result),accepted_body_variants=len(VARIANTS),
        selected_origins=dict(collections.Counter(v['origin'] for v in result)),splits=dict(collections.Counter(v['split'] for v in result)),
        scopes=dict(collections.Counter(v['artifact_scope'] for v in result)),grades=dict(collections.Counter(v['grade'] for v in result)),
        complete_work_scopes=sum(v['counts_as_complete_work_scope'] for v in result),fragments=sum(not v['counts_as_complete_work_scope'] for v in result),
        higher_grade_full_composition_scopes=sum(v['counts_as_higher_grade_full_composition_scope'] for v in result),
        train_complete_work_scopes=sum(v['counts_as_complete_work_scope'] and v['split']=='train' for v in result),
        train_higher_grade_full_composition_scopes=sum(v['counts_as_higher_grade_full_composition_scope'] and v['split']=='train' for v in result),
        body_characters=sum(v['body_characters'] for v in result),body_under300_characters=sum(v['body_characters']<300 for v in result),
        fields={field:dict(collections.Counter(v[field]['status'] for v in result)) for field in ['final_query','qa','outline','material']},
        prior82_parent_ids_retained=True,semantic_independent_original_work_count=None,formal_train_ready_works=0,
        minimum_independent_train_works=6000,minimum_higher_grade_full_compositions=3000,
        source_hashes_are_not_plot_independence=True,source_grade_not_changed=True,selected_versions_not_added_as_new_parents=True,
        original_frozen_scores_unchanged=True,student_training_performed=False,student_go_stop_observed=False,
        teacher_model_comparison_not_causal=True,task_label_hits=0,forbidden640_hits=0,training_ready=False,deployment=False)
    for path in list(REGISTRY):assert sha((ROOT/path).read_bytes())==REGISTRY[path]['sha256'],('drift during build',path)
    outputs={'reviewed-source-parent-ledger.jsonl':''.join(canonical(v)+'\n' for v in result),
             'source-registry.json':json.dumps(REGISTRY,ensure_ascii=False,sort_keys=True,indent=2)+'\n',
             'input-review-counts.json':json.dumps(INPUT_COUNTS,ensure_ascii=False,sort_keys=True,indent=2)+'\n',
             'summary.json':json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n'}
    for name,text in outputs.items():
        with (HERE/name).open('x',encoding='utf-8',newline='\n') as f:f.write(text)
    print(canonical(summary));print(canonical({name:sha((HERE/name).read_bytes()) for name in outputs}))

if __name__=='__main__':main()
