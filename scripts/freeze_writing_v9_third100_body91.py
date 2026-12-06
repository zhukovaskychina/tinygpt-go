"""Select exact already-reviewed body identities; creates no prose or queries."""
from pathlib import Path
from datetime import datetime
from collections import Counter
from review_writing_v9_root26 import rows,sha,tsha,dig,canon,write
from finalize_writing_v9_root26_review import replay

BASE=Path('data/balanced-writing-v1/body-batch-v9')
OUT=BASE/'third100-body-content-reviewed91-v1'
RECEIPTS=[
('201-250-comprehensive-independent-v1/reviews.actual50.jsonl','fce077ec5403cd65e148004656e02afa66c5aa4535641818d7aa089baf58bb55','accept',30,'teacher original; comprehensive independent full-text review'),
('201-250-edits19-root-independent-v1/reviews.actual19.jsonl','5a8de5243610ae84b2911ed1c8b7b0212516dc7f91ed74bbb209f044b02d743c','accept_edited_body_candidate',19,'comprehensive edited v2; root independent full-text review'),
('251-300-root-independent-v1/reviews.actual50.jsonl','cbe35fd1aeb7ba2dc7196fec7c20958eacb9f09188069fea7ae6a0cde8ded958','accept_original_candidate',18,'teacher original; root independent full-text review'),
('251-300-root-editor24-independent-v1/reviews.actual24.jsonl','6f4716e23df2a9014315b358ca2803d902a2ca6ae412a6ed70c7352318632c94','accept',24,'root edited; comprehensive independent full-text review')]

def main():
    original={};files={}
    for name in ['first50','last50']:
        p=BASE/f'201-300-full-review-input-v1/{name}.full-review.input.jsonl';files[str(p)]=sha(p)
        for line,r in enumerate(rows(p),1):original[r['sequence']]=(r,p,line)
    assert len(original)==100
    selected=[]
    for name,expected,accept,n,version in RECEIPTS:
        p=BASE/name;assert sha(p)==expected;files[str(p)]=expected;found=0
        for line,r in enumerate(rows(p),1):
            if r['decision']!=accept:continue
            found+=1;seq=r['sequence'];i,ip,il=original[seq];j=i['job'];m=j['metadata']
            if 'full_original_input' in r:
                c=None;b=r['full_original_input']['body_raw'];selected_source=ip;selected_line=il
                assert r['full_original_input']==i
            elif 'source_selected_candidate_file' in r:
                selected_source=Path(r['source_selected_candidate_file']);assert sha(selected_source)==r['source_selected_candidate_file_sha256']
                files[str(selected_source)]=sha(selected_source)
                selected_line,c=next((k,c) for k,c in enumerate(rows(selected_source),1) if c['sequence']==seq)
                b=c['body_after_raw'];assert b==r['body_raw'] and tsha(b)==r['body_raw_sha256']
            elif 'full_root_candidate' in r:
                c=r['full_root_candidate'];b=c['body_raw'];selected_source=BASE/'251-300-root-editor-v1/edits.actual24.candidate.jsonl'
                assert sha(selected_source)==r['source_file_sha256'];files[str(selected_source)]=sha(selected_source)
                selected_line,stored=next((k,c) for k,c in enumerate(rows(selected_source),1) if c['sequence']==seq)
                assert stored==c and dig(c)==r['root_candidate_row_sha256']
            else:
                c=None;b=r['body_raw'];selected_source=ip;selected_line=il
                assert b==i['body_raw'] and tsha(b)==r['body_raw_sha256']
            if c:
                if 'body_before_raw' in c:
                    before=c['body_before_raw'];assert before==i['body_raw']
                    for op in c['editing_operations']:
                        a,z=op['start_in_previous_text'],op['end_in_previous_text']
                        assert before[a:z]==op['before']
                        before=before[:a]+op['after']+before[z:]
                    assert before==b and tsha(b)==c['body_after_raw_sha256']
                else:
                    assert c['source_body_raw']==i['body_raw']
                    assert replay(c['source_body_raw'],c['operations'])==b
                assert c['parent_document_id']==m['original_work_id']
            assert tsha(i['body_raw'])==i['body_raw_sha256'] and dig(j)==i['raw']['job_sha256']
            for key in ['source_raw_file','source_jobs_file']:
                source=Path(i[key]);assert sha(source)==i[key+'_sha256'];files[str(source)]=sha(source)
            assert r['parent_document_id']==m['original_work_id'] and r['sequence']==seq
            selected.append(dict(sequence=seq,parent_document_id=m['original_work_id'],original_work_id=m['original_work_id'],title=m['title'],grade=m['grade'],genre=m['genre'],artifact_scope=m['artifact_scope'],source_card_brief=m['content_brief'],source_card_sha256=m['source_card_sha256'],selected_version=version,body_raw=b,body_raw_sha256=tsha(b),original_teacher_body_sha256=i['body_raw_sha256'],selected_body_artifact=str(selected_source),selected_body_artifact_sha256=sha(selected_source),selected_body_artifact_line=selected_line,source_original_input=str(ip),source_original_input_sha256=sha(ip),source_original_input_line=il,source_job_sha256=dig(j),source_raw_file=i['source_raw_file'],source_raw_file_sha256=i['source_raw_file_sha256'],source_jobs_file=i['source_jobs_file'],source_jobs_file_sha256=i['source_jobs_file_sha256'],body_content_review_pass=True,content_approval_receipt=str(p),content_approval_receipt_sha256=sha(p),content_approval_receipt_line=line,content_approval_receipt_row_sha256=dig(r),content_approval_decision=accept,reviewer=r.get('reviewer',r.get('review_identity','comprehensive_trainer independent of root editor')),ledger_compiler='comprehensive_trainer; this compilation is source identity verification, not a new self-review',fulltext_read_claim_is_only_the_referenced_actual_receipt=True,source_card_all_details_pass=None,query_review_pass=False,split='pending final group split freeze',global_near_duplicate_review_pass=False,independent_plot_certified=False,go_final_encoder_verified=False,student_stop_verified=False,training_ready=False,deployment=False))
        assert found==n,(name,found,n)
    selected.sort(key=lambda r:r['sequence']);assert len(selected)==91 and len({r['sequence'] for r in selected})==91 and len({r['parent_document_id'] for r in selected})==91
    omitted=sorted(set(original)-{r['sequence'] for r in selected});assert len(omitted)==9 and 232 in omitted
    OUT.mkdir(exist_ok=False);target=OUT/'parents.actual91.content-reviewed.jsonl'
    with target.open('x',encoding='utf8') as f:
        for r in selected:f.write(canon(r)+'\n')
    write(OUT/'manifest.json',dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),parent_rows=91,source_identity_only=True,selection_counts=[30,19,18,24],original_sequence_scope=[201,300],omitted_quarantine_sequences=omitted,grade_counts=dict(Counter(r['grade'] for r in selected)),genre_counts=dict(Counter(r['genre'] for r in selected)),exact_body_duplicate_groups=[{'sha256':h,'sequences':[r['sequence'] for r in selected if r['body_raw_sha256']==h]} for h,n in Counter(r['body_raw_sha256'] for r in selected).items() if n>1],source_hashes=files,output_sha256=sha(target),no_new_query_authored=True,no_new_body_authored=True,no_new_content_judgment=True,no_self_approval_of_19_edits=True,root_19_receipt_SHA=RECEIPTS[1][1],new_parent_count=0,independent_plot_certified=False,training_ready=False,deployment=False))
    print(canon({p.name:sha(p) for p in OUT.iterdir()}))

if __name__=='__main__':main()
