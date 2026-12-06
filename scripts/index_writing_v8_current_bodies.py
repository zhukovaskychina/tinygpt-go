"""Compile exact existing body approvals; this performs no new prose review."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import json,re
from review_writing_v8_last76 import sha,tsha,dig,canon,write

BASE=Path('data/balanced-writing-v1/body-batch-v8')
OUT=BASE/'current-body-reviewed183-index-v1'
CACHE={};HASHES={};INDEX=[];EXCLUDED=[];PLAN_META={}

def load(path,expected=None):
    p=Path(path)
    if not p.is_absolute() and not str(p).startswith(('data','out')):p=BASE/p
    if str(p) not in CACHE:
        h=sha(p)
        if expected:assert h==expected,(p,h,expected)
        CACHE[str(p)]=list(map(json.loads,p.read_text(encoding='utf8').splitlines()));HASHES[str(p)]=h
    elif expected:assert HASHES[str(p)]==expected
    return p,CACHE[str(p)]

def mapping(path,key='parent_document_id',expected=None):
    p,rs=load(path,expected);out={r[key]:r for r in rs};assert len(out)==len(rs);return p,out

def ref(path,r,text_field=None):
    p,rs=load(path);hits=[i for i,x in enumerate(rs,1) if x==r];assert len(hits)==1,(p,len(hits))
    return dict(path=str(p),sha256=HASHES[str(p)],line=hits[0],canonical_row_sha256=dig(r),text_field=text_field)

def parent(r):return r.get('parent_document_id',r.get('document_id',r.get('original_work_id',r.get('job',{}).get('metadata',{}).get('original_work_id'))))

def add(group,sp,sr,field,ap,ar,raw_hash,source_job,source_ref,version,metadata_inheritance=None):
    body=sr[field];pid=parent(sr);m=dict(source_job['metadata']);assert m['original_work_id']==pid
    m.setdefault('artifact_scope',sr.get('artifact_scope',ar.get('artifact_scope',ar.get('source_scope',ar.get('actual_purpose_scope')))))
    scope_basis='generation job or exact selected/approved artifact scope'
    if m['artifact_scope'] is None and '创作一篇完整的' in source_job['prompt'] and m['genre'] in ['写人','写景','状物','记叙']:
        m['artifact_scope']='完整叙事/描写习作'
        scope_basis='source teacher prompt explicitly requests complete ordinary-genre work; label normalization only, not new completeness approval'
    assert m['artifact_scope'] is not None,(pid,'missing scope in generation job and approved artifacts')
    assert tsha(body)==raw_hash
    assert ar.get('decision')=='accept';assert parent(ar)==pid
    for grade_key in ['grade','source_grade']:
        if grade_key in sr:assert sr[grade_key]==m['grade']
        if grade_key in ar:assert ar[grade_key]==m['grade']
    for scope_key in ['artifact_scope','source_scope']:
        if scope_key in sr:assert sr[scope_key]==m['artifact_scope']
        if scope_key in ar:assert ar[scope_key]==m['artifact_scope']
    flat=sr.get('body')
    if flat is not None:
        assert isinstance(flat,str)
        # Historical exports may additionally remove spaces. Preserve both identities.
        assert re.sub(r'\s','',flat)==re.sub(r'\s','',body)
    paragraphs=[s for s in re.split(r'\n\s*\n',body) if s.strip()]
    INDEX.append(dict(parent_document_id=pid,original_work_id=pid,source_group=group,selected_version=version,selected_title=sr.get('title',sr.get('source_title',m['title'])),source_plan_title=m['title'],grade=m['grade'],genre=m['genre'],artifact_scope=m['artifact_scope'],scope_basis=scope_basis,grade_basis='source target reading/writing grade, not actor age',raw_body=body,raw_body_sha256=tsha(body),raw_paragraph_count=len(paragraphs),raw_paragraph_count_policy='nonempty blank-line-separated blocks; raw text retained byte-for-byte as UTF8 content',raw_line_count=len(body.splitlines()),raw_characters=len(body),selected_artifact=ref(sp,sr,field),inherited_fulltext_approval=ref(ap,ar),inherited_approval_decision=ar['decision'],inherited_approval_reviewer=ar.get('reviewer',ar.get('review_identity')),approved_raw_body_sha256=raw_hash,approved_body_hash_policy=ar.get('body_sha_policy','exact selected raw body checked against the referenced full-text receipt'),body_SHA_matches_prior_fulltext_approval=True,metadata_only_inheritance=metadata_inheritance,fulltext_re_read_during_index=False,new_content_verdict=None,source_job_id=source_job['id'],source_job_canonical_sha256=dig(source_job),source_job=source_job,source_generation_ref=source_ref,historical_flattened_body=flat,historical_flattened_body_sha256=tsha(flat) if flat is not None else None,historical_flattening_equals_newline_only=(flat==''.join(body.splitlines())) if flat is not None else None,prospective_newline_only_body_sha256=tsha(''.join(body.splitlines())),student_export_adapter_not_selected_or_certified_by_index=True,query_review_pass=False,global_plot_independence_pass=False,group_split_pass=False,Go_final_encoder_pass=False,student_stop_pass=False,exposure_frozen=False,training_ready=False,deployment=False,new_parent_count=0))

def exclude(group,r,path,reason):
    EXCLUDED.append(dict(parent_document_id=parent(r),source_group=group,prior_decision=r['decision'],reason=reason,approval_or_quarantine_receipt=ref(path,r),new_review_performed=False,training_ready=False,deployment=False))

def generation(path,raw_field):
    p,rs=load(path);result={}
    for r in rs:
        j=r['job'];pid=j['metadata']['original_work_id'];assert pid==j['id'] and pid not in result
        b=r[raw_field];assert r['raw']['raw_text']==b and dig(j)==r['raw']['job_sha256']
        assert tsha(b)==r.get('body_raw_sha256',r.get('raw_body_sha256'))
        for kind,key in [('raw','job_id'),('jobs','id')]:
            pp,rr=load(r['source_'+kind+'_file'],r['source_'+kind+'_file_sha256'])
            actual=next(v for v in rr if v[key]==pid)
            assert actual==r['raw' if kind=='raw' else 'job']
        result[pid]=(r,j,ref(p,r,raw_field))
    return p,result

def main():
    planp,plans=load('frozen-plain-t0-v2-reading/jobs.body.jsonl','886426f2edcbe0f41508c465d35089eaeaeca9c57199f9422cab313e02a0b00c')
    plan={r['metadata']['original_work_id']:r for r in plans};assert len(plan)==200
    PLAN_META.update({k:v['metadata'] for k,v in plan.items()})

    # Qwen3-8B native-thinking explicit final: 15 original + 9 separately approved edits.
    np,native=mapping('native24-independent-review-v1/bodies.reviewed-candidate.jsonl','document_id','fc6205c97251586cb2aa2462fc04704b422e90197a0cccbe1d4edfe9961adeaf')
    rp,review=mapping('native24-independent-review-v1/reviews.jsonl',expected='474099f757b3c2114a59c4c73a1213f2a380e3175b8f050caf43a91fc5599a60')
    ep,edits=mapping('native9-local-editor-v1/bodies.candidate.jsonl',expected='1a2165b3b4bb07f30cab51ffcff7f445327593c5115ca6a5b6fa82ab3d4f0842')
    ap,approved=mapping('native9-independent-root-v1/reviews.jsonl',expected='7780e21693b39186229ac0e80d6c565d913e6a6da57ea07da88b6801ab479bf0')
    summary=json.loads((BASE/'native24-independent-review-v1/summary.json').read_text(encoding='utf8'))
    for source in summary['source_files'].values():assert sha(Path(source['path']))==source['sha256'];HASHES[source['path']]=source['sha256']
    fp,finals=load(summary['source_files']['finals']['path'],summary['source_files']['finals']['sha256'])
    jp,jobs=load(summary['source_files']['jobs']['path'],summary['source_files']['jobs']['sha256'])
    for pid,r in review.items():
        n=native[pid];f=next(v for v in finals if v['job_id']==pid);j=next(v for v in jobs if v['id']==pid)
        assert f['explicit_final_text']==n['body_raw_explicit_final'] and tsha(f['explicit_final_text'])==r['body_sha256']
        assert dig(f)==n['source_final_row_sha256'] and dig(j)==f['job_sha256']==r['job_sha256']
        src=dict(explicit_final=ref(fp,f,'explicit_final_text'),job=ref(jp,j),thought_excluded=True)
        if r['decision']=='accept':add('qwen3_8b_native24',np,n,'body_raw_explicit_final',rp,r,r['body_sha256'],j,src,'original explicit final')
        else:
            assert r['decision']=='minor_edit';e=edits[pid];a=approved[pid]
            assert tsha(e['body_raw'])==a['edited_raw_sha256'] and tsha(e['body'])==a['edited_body_sha256']
            add('qwen3_8b_native24',ep,e,'body_raw',ap,a,a['edited_raw_sha256'],j,src,'native9 local editorial version; root existing full-text approval')

    # Qwen3.5-9B stopped request's 24 complete rows: 23 selected, 0109 isolated.
    stoppedp,stopped=generation('qwen35-v4-stopped24-review-input-v1/all24.full-review.input.jsonl','raw_body')
    r1p,r1=mapping('qwen35-first12-root-review-v1/reviews.actual12.jsonl',expected='72e6fa49c8b655aa6dd9b67af3b6cbf4f8b4bc4bc8a4918c6de04aa252fa029e')
    e1p,e1=mapping('qwen35-first12-root-review-v1/edits.actual6.candidate.jsonl',expected='1a960c940ed9f19057c4f96f72198d8e92832856a560c24e26f5d4cdc0c4b125')
    a1p,a1=mapping('qwen35-edited6-independent-essay-scale-v1/reviews.actual6.jsonl',expected='01f6e66af2f0ff1f4e997b71e214d8ee3abd44cdbdc4be62ae200eeb70d19d61')
    v2p,v2=mapping('qwen35-first12-root-local-v2/body0118.candidate.jsonl',expected='1b960721c5de8fadd4d82ca7ee38468224a3bd732c933bd0003d689efce8c57d')
    a2p,a2=mapping('qwen35-edited1-followup-independent-v2/review.actual1.jsonl',expected='52424de75137bf7b8aec03145c96b913800ea548a2ace14ed947bd38eacaa3c6')
    for pid,r in r1.items():
        source,j,sref=stopped[pid];assert r['raw_body']==source['raw_body'] and r['raw_body_sha256']==tsha(source['raw_body'])
        if r['decision']=='quarantine':exclude('qwen35_9b_stopped24',r,r1p,'Original parent 0109 quarantined, no approved replacement');continue
        if r['decision']=='accept':add('qwen35_9b_stopped24',stoppedp,source,'raw_body',r1p,r,r['raw_body_sha256'],j,sref,'teacher original; root existing full-text approval')
        elif pid in v2:
            a=a2[pid];assert a['body_sha256']==tsha(v2[pid]['body_raw']);add('qwen35_9b_stopped24',v2p,v2[pid],'body_raw',a2p,a,a['body_sha256'],j,sref,'root0118 followup v2; essay independent approval')
        else:
            a=a1[pid];assert a['decision']=='accept' and a['body_sha256']==e1[pid]['edited_body_sha256'];add('qwen35_9b_stopped24',e1p,e1[pid],'edited_body_raw',a1p,a,a['body_sha256'],j,sref,'root local edit v1; essay independent approval')
    r2p,r2=mapping('last12-legacy-independent-v1/original-reviews.actual12.jsonl',expected='3ea7d3416f748a2baabcaf6e2fb218319f48d02fca4fbdeef5c4215e89b08513')
    e2p,e2=mapping('last12-legacy-independent-v1/local-edits.actual7.candidate.jsonl',expected='6a1f414946324cb5b246eead2e5e2438d626068849b5d9676f0c418171c4c99b')
    b2p,b2=mapping('last12-edited7-independent-root-v1/reviews.actual7.jsonl',expected='8afde6dc03194eb4232f0514347e1aefd9b01fc6a6a5f66e37fffa976eb4c535')
    for pid,r in r2.items():
        source,j,sref=stopped[pid];assert r['body_raw']==source['raw_body']
        if r['decision']=='accept':add('qwen35_9b_stopped24',r2p,r,'body_raw',r2p,r,r['body_raw_sha256'],j,sref,'teacher original; legacy existing full-text approval')
        else:
            a=b2[pid];assert a['body_raw_sha256']==e2[pid]['body_after_raw_sha256'];add('qwen35_9b_stopped24',e2p,e2[pid],'body_after_raw',b2p,a,a['body_raw_sha256'],j,sref,'legacy local edit; root existing full-text approval')

    # OMP first76: 32 original + 38 edits; four latest wrappers are metadata-only v2.
    ompp,omp=generation('qwen35-omp1-152-review-input-v1/all152.full-review.input.jsonl','body_raw')
    op,orig=mapping('omp1-first76-legacy-independent-v1/original-reviews.actual76.jsonl',expected='6671e4d18f976d3873ab3de5d3313bda2dd6c0ae8d66d141c07dd4970f9c88b6')
    cp,cand=mapping('omp1-first76-legacy-independent-v1/local-edits.actual38.candidate.jsonl',expected='38949d6cdab5bdd9c9420d9876eff91fed146a95f52bad2e0d10c6e193db5cb8')
    tp,two=mapping('omp1-first76-legacy-independent-v1/local-edit-followup.actual2.v2.candidate.jsonl',expected='6be9bc1e752eb375cd50e1af880e6ff30b2711b02e944fe07b161970ba7325a8')
    rp,rev=mapping('omp1-first76-edits-independent-v1/reviews.actual38.jsonl',expected='d86865d25b31d72c3e80a000c0afe59c5fc0d6d75c76689db9683eec82798798')
    lp,latest=mapping('omp1-first38-root-followup4-v2/bodies.actual4.candidate.jsonl',expected='8f28c4079ca7758b4c742632b20b0b1c5f47bf612d2e025830f4b2c80cc64888')
    vap,va=mapping('omp1-first38-root-followup4-independent-v1/reviews.actual4.jsonl',expected='297f5cedcf13ee2c2133f4dff4a61475bd931eba471060ac4aa980fb01f9e6a7')
    old4p,old4=mapping('omp1-first38-root-followup4-v1/bodies.actual4.candidate.jsonl',expected='1b1868d71b22537165d0247e0abead40a5a67f33e1d0803bfd388e69001c7cd3')
    for pid,r in orig.items():
        source,j,sref=omp[pid];assert source['body_raw']==r['body_raw']
        if r['decision']=='reject':exclude('qwen35_omp_first76',r,op,'Original isolated parent, no approved replacement');continue
        if r['decision']=='accept':add('qwen35_omp_first76',op,r,'body_raw',op,r,r['body_raw_sha256'],j,sref,'teacher original; legacy existing full-text approval');continue
        if pid in latest:
            c=latest[pid];a=va[pid];assert c['body_after_raw']==old4[pid]['body_after_raw']==a['full_root_candidate']['body_after_raw']
            add('qwen35_omp_first76',lp,c,'body_after_raw',vap,a,c['body_after_raw_sha256'],j,sref,'root followup4 v2 metadata repair; v1 full-text approval inherited',dict(body_unchanged=True,prior_wrapper=ref(old4p,old4[pid]),no_new_fulltext_review=True))
        else:
            cpick=tp if pid in two else cp;c=two[pid] if pid in two else cand[pid];a=rev[pid]
            assert a['decision']=='accept' and a['full_original_and_edited_candidate']['body_after_raw']==c['body_after_raw']
            add('qwen35_omp_first76',cpick,c,'body_after_raw',rp,a,c['body_after_raw_sha256'],j,sref,'legacy local edit latest v2 where applicable; comprehensive existing full-text approval')

    # OMP last76: 16 originals + 49 v2 edits + leaf0072 latest metadata wrapper v4.
    op,orig=mapping('qwen35-omp1-last76-independent-v1/reviews.actual76.jsonl',expected='ba202de196e38893240b259dcdd031216e52c44f6ee2eec535599149dbd28903')
    cp,cand=mapping('qwen35-omp1-last76-independent-v1/editor-candidates-v2/bodies.actual50.candidate.jsonl',expected='ac66386048e0b660fc6b9906fe1250ba1cb9bf539ccea2e169f6fcd61c82c21f')
    ap,approved=mapping('comp-edited50-independent-essay-scale-v1/reviews.actual50.jsonl',expected='930acc86d2b62065b84f1a015385e418c9ff5b38ccd2f8b0dd1833394e7b44f6')
    leafp,leaf=mapping('comp50-root-leaf-followup1-v4/body0072-leaf.candidate.jsonl',expected='d2416552ab5e96a092941f332168f75289abcae2f3ebef7a3814a0ae0ca0651f')
    prevp,prev=mapping('comp50-root-leaf-followup1-v3/body0072-leaf.candidate.jsonl',expected='4ba3975cafc989686ad6de9a63f1f57e562c500955bc4ca8ff9eae19e56053eb')
    lap,lar=mapping('data/balanced-writing-v1/followup-leaf-earmuffs-independent-essay-scale-v1/reviews.actual2.jsonl',expected='352a9f3353f73445ffd3833dc417c1597b73f16397cf7495301868d0fc5efe88')
    for pid,r in orig.items():
        source,j,sref=omp[pid];assert r['full_original_input_record']['body_raw']==source['body_raw']
        if r['decision']=='rewrite_quarantine':exclude('qwen35_omp_last76',r,op,'Original rewrite/quarantine, no approved replacement');continue
        if r['decision']=='accept':add('qwen35_omp_last76',ompp,source,'body_raw',op,r,r['raw_body_sha256'],j,sref,'teacher original; comprehensive existing full-text approval');continue
        if pid in leaf:
            c=leaf[pid];a=lar[pid];assert c['edited_body']==prev[pid]['edited_body'] and tsha(c['edited_body'])==a['body_sha256'] and c['metadata_only_body_unchanged'] is True
            add('qwen35_omp_last76',leafp,c,'edited_body',lap,a,a['body_sha256'],j,sref,'root leaf0072 metadata-only v4; essay v3 full-text approval inherited',dict(body_unchanged=True,prior_wrapper=ref(prevp,prev[pid]),no_new_fulltext_review=True))
        else:
            c=cand[pid];a=approved[pid];assert a['body_sha256']==c['edited_body_sha256']
            add('qwen35_omp_last76',cp,c,'edited_body',ap,a,a['body_sha256'],j,sref,'comprehensive edit v2; essay existing full-text approval')

    selected={r['parent_document_id'] for r in INDEX};excluded={r['parent_document_id'] for r in EXCLUDED}
    assert len(INDEX)==len(selected)==183 and len(EXCLUDED)==len(excluded)==17
    assert not selected&excluded and selected|excluded==set(plan)
    assert Counter(r['source_group'] for r in INDEX)==dict(qwen3_8b_native24=24,qwen35_9b_stopped24=23,qwen35_omp_first76=70,qwen35_omp_last76=66)
    for r in INDEX:
        m=plan[r['parent_document_id']]['metadata'];assert (r['grade'],r['genre'])==(m['grade'],m['genre'])
        if 'artifact_scope' in m:assert r['artifact_scope']==m['artifact_scope']
    OUT.mkdir(exist_ok=False);index=OUT/'parents.actual183.body-version-index.jsonl'
    with index.open('x',encoding='utf8') as f:
        for r in sorted(INDEX,key=lambda r:r['parent_document_id']):f.write(canon(r)+'\n')
    with (OUT/'excluded.actual17.jsonl').open('x',encoding='utf8') as f:
        for r in sorted(EXCLUDED,key=lambda r:r['parent_document_id']):f.write(canon(r)+'\n')
    flatdiff=[r['parent_document_id'] for r in INDEX if r['historical_flattening_equals_newline_only'] is False]
    write(OUT/'manifest.json',dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),compiler='comprehensive_trainer; index of existing approvals only',code_sha256=sha(Path(__file__)),source_plan=ref(planp,plans[0])|dict(rows=200,first_row_ref_only=True),source_files_SHA256=HASHES,selected_parent_versions=183,excluded_parents=17,selected_group_counts=dict(Counter(r['source_group'] for r in INDEX)),grade_counts=dict(Counter(r['grade'] for r in INDEX)),genre_counts=dict(Counter(r['genre'] for r in INDEX)),scope_counts=dict(Counter(r['artifact_scope'] for r in INDEX)),raw_body_characters=sum(r['raw_characters'] for r in INDEX),paragraph_counts=dict(Counter(r['raw_paragraph_count'] for r in INDEX)),metadata_only_latest_wrappers=[r['parent_document_id'] for r in INDEX if r['metadata_only_inheritance']],historical_flattening_extra_whitespace_removal_parents=flatdiff,historical_flattening_not_silently_normalized=True,all183_selected_raw_body_SHA_exactly_matches_prior_fulltext_approval=True,all183_selected_artifact_and_approval_file_line_canonical_row_SHA_bound=True,all200_source_parents_accounted_once=True,selected_excluded_overlap=0,new_fulltext_prose_reviews=0,new_query_authorships=0,new_parent_count=0,independent_qualified_work_count=None,formal_training_ready=0,global_plot_independence_pass=False,group_split_pass=False,Go_final_encoder_pass=False,student_stop_pass=False,exposure_frozen=False,training_ready=False,deployment=False,index_sha256=sha(index)))
    write(OUT/'artifact-index.json',{str(p):sha(p) for p in sorted(OUT.iterdir()) if p.is_file()})
    print(canon(dict(parents=len(INDEX),excluded=len(EXCLUDED),groups=dict(Counter(r['source_group'] for r in INDEX)),index_sha256=sha(index),manifest_sha256=sha(OUT/'manifest.json'),artifact_index_sha256=sha(OUT/'artifact-index.json'))))
if __name__=='__main__':main()
