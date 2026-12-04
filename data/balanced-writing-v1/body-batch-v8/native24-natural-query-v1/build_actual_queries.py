"""Author48 natural request candidates against24 actual selected bodies; never self-approve."""
import collections,hashlib,json,re
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
HERE=Path(__file__).resolve().parent
BASE=HERE.parent
def sha(v):return hashlib.sha256(v.encode('utf-8') if isinstance(v,str) else v).hexdigest()
def can(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def rows(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
def main():
    bp=BASE/'native24-independent-review-v1/bodies.reviewed-candidate.jsonl';rp=BASE/'native24-independent-review-v1/reviews.jsonl';ep=BASE/'native9-local-editor-v1/bodies.candidate.jsonl'
    assert sha(bp.read_bytes())=='fc6205c97251586cb2aa2462fc04704b422e90197a0cccbe1d4edfe9961adeaf'
    assert sha(rp.read_bytes())=='474099f757b3c2114a59c4c73a1213f2a380e3175b8f050caf43a91fc5599a60'
    assert sha(ep.read_bytes())=='1a2165b3b4bb07f30cab51ffcff7f445327593c5115ca6a5b6fa82ab3d4f0842'
    original=rows(bp);reviews={r['document_id']:r for r in rows(rp)};edited={d['parent_document_id']:d for d in rows(ep)}
    authored={d['parent']:d for d in rows(HERE/'authored-contexts.jsonl')};assert len(original)==len(authored)==24 and len(edited)==9
    forbidden=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf-8'))['forbidden_entities'];labels=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
    output=[];audit=[];flat=[]
    for n,old in enumerate(original,1):
        parent=old['original_work_id'];r=reviews[old['document_id']];is_edit=r['decision']=='minor_edit'
        d=edited[parent] if is_edit else old;path=ep if is_edit else bp;assert sha(d['body'])==d['body_sha256']
        assert d['grade']==old['grade'] and d['genre']==old['genre'] and d['artifact_scope']==old['artifact_scope']
        assert d['original_work_id']==parent and r['flattened_body_sha256']==old['body_sha256']
        a=authored[parent];evidence=[]
        for quote in a['evidence']:
            hits=[m.start() for m in re.finditer(re.escape(quote),d['body'])];assert hits,(parent,quote)
            evidence.append(dict(quote=quote,occurrences=[dict(start=s,end=s+len(quote)) for s in hits]))
        form={'写人':'写人作文','写景':'写景作文','状物':'状物作文','记叙':'作文'}[d['genre']]
        generic=f"请写一篇题为《{d['title']}》的{form}。"
        variants=[]
        for kind,text in [('open_title',generic),('grounded_context',a['specific_query'])]:
            assert not any(s in text+d['body'] for s in forbidden+labels)
            v=dict(query_id=parent+'-native24-natural-'+kind+'-v1',variant=kind,final_query=text,final_query_sha256=sha(text),
                literal_body_evidence=evidence if kind=='grounded_context' else [],open_request_allows_other_valid_works=kind=='open_title',
                query_review_pass=False,independent_full_body_query_review_required=True)
            variants.append(v);flat.append(dict(**v,document_id=d['document_id'],parent_document_id=parent,original_work_id=parent,
                body_sha256=d['body_sha256'],grade=d['grade'],genre=d['genre'],artifact_scope=d['artifact_scope'],title=d['title'],
                source_body_file=str(path.relative_to(ROOT)),source_body_file_sha256=sha(path.read_bytes()),source_body_row_sha256=sha(can(d)),
                author='Codex /root/essay_scale AI; not own independent query reviewer',selected_for_training=False,training_ready=False,deployment=False))
        output.append(dict(sequence=n,document_id=d['document_id'],parent_document_id=parent,original_work_id=parent,
            body=d['body'],body_sha256=d['body_sha256'],body_raw_preserved=d.get('body_raw',d.get('body_raw_explicit_final')),
            body_source_kind='editorial_revision_of_explicit_final' if is_edit else 'teacher_explicit_final',
            source_full_body_record=d,source_full_body_record_sha256=sha(can(d)),
            source_body_file=str(path.relative_to(ROOT)),source_body_file_sha256=sha(path.read_bytes()),
            original_native_body_record=old,original_native_body_file_sha256=sha(bp.read_bytes()),original_native_review_receipt=r,
            original_native_review_file_sha256=sha(rp.read_bytes()),
            current_body_independent_review_binding='root reported9 accepted; archived receipt pending binding' if is_edit else 'original accepted receipt matches exact original flattened body',
            grade=d['grade'],grade_basis='unchanged source target reading/writing grade; not protagonist age',genre=d['genre'],artifact_scope=d['artifact_scope'],title=d['title'],
            scope_policy_sha256=r['scope_policy_sha256'],query_variants=variants,author_full_current_body_read=True,
            author='Codex /root/essay_scale AI; source-card author and editor of9 bodies; not independent reviewer of own queries',
            query_review_pass=False,selected_variant=None,source_grade_scope_parent_not_changed=True,body_not_edited_during_query_authoring=True,
            same_parent_versions_not_counted_twice=True,exposure_selection='pending root freeze',
            semantic_independence_not_certified_by_parent_id=True,split='pending native-final split freeze',
            student_go_single_paragraph_and_stop_acceptance=False,training_ready=False,deployment=False))
        audit.append(dict(document_id=d['document_id'],original_work_id=parent,body_sha256=d['body_sha256'],grade_scope_parent_unchanged=True,
            latest_selected_version='edited9' if is_edit else 'original15',query_variants=2,source_and_body_hashes_verified=True,quote_offsets_verified=True,
            title_byte_equal_to_selected_body_metadata=True,title_body_semantic_review_pending=True,task_label_hits=0,forbidden640_hits=0,query_review_pass=False))
    assert len({d['original_work_id'] for d in output})==24 and len(flat)==48
    groups=collections.defaultdict(list)
    for d in flat:groups[d['final_query_sha256']].append(d['query_id'])
    duplicates=[dict(query_sha256=h,query_ids=ids,action='report_only_keep_all_parents') for h,ids in groups.items() if len(ids)>1]
    files={'queries.actual24.candidate.jsonl':output,'query-variants.actual48.candidate.jsonl':flat,'mechanical-audit24.jsonl':audit,'duplicate-groups.report-only.jsonl':duplicates}
    for name,data in files.items():
        with (HERE/name).open('x',encoding='utf-8',newline='\n') as f:f.write(''.join(can(d)+'\n' for d in data))
    manifest=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),actual_parents=24,actual_query_variants=48,
        selected_original15=15,selected_latest_edits9=9,parent_version_duplicates_added=0,source_grade_not_person_age=True,
        source_body_original_file_sha256=sha(bp.read_bytes()),source_body_edited_file_sha256=sha(ep.read_bytes()),source_original_review_sha256=sha(rp.read_bytes()),
        authored_contexts_sha256=sha((HERE/'authored-contexts.jsonl').read_bytes()),all_current24_full_bodies_read_by_author=True,
        current_body_edits=0,new_source_works_from_queries=0,query_independent_approvals=0,query_review_pass=False,training_variants_selected=0,
        by_grade=dict(collections.Counter(d['grade'] for d in output)),by_genre=dict(collections.Counter(d['genre'] for d in output)),
        query_length_characters={kind:dict(minimum=min(len(d['final_query']) for d in flat if d['variant']==kind),maximum=max(len(d['final_query']) for d in flat if d['variant']==kind)) for kind in ['open_title','grounded_context']},
        duplicate_query_groups=len(duplicates),duplicates_not_deleted=True,packer_not_changed=True,
        prior337_frozen_set_not_modified=True,task_labels_all_positions_hits=0,forbidden640_hits=0,teacher_jobs=0,gpu_calls=0,
        body9_archived_root_receipt_binding_pending=True,author_is_not_own_independent_reviewer=True,
        student_training_performed=False,training_ready=False,deployment=False,
        outputs={name:sha((HERE/name).read_bytes()) for name in files})
    with (HERE/'manifest.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(can(manifest));print('manifest_sha256='+sha((HERE/'manifest.json').read_bytes()))
if __name__=='__main__':main()
