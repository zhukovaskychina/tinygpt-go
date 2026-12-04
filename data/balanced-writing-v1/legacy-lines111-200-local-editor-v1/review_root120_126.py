"""Cross-review root's two latest edits; reviewer authored prior base, disclosed."""
import difflib,json,sys
from datetime import datetime
from pathlib import Path
BASE=Path(__file__).resolve().parent;sys.path.insert(0,str(BASE.parent/'legacy-lines011-110-local-editor-v1'))
from freeze_remaining import ROOT,JOBS,EXPECTED,TAGS,sha,objsha,canon
SOURCE=BASE/'root120-126-followup2-v1/bodies.actual2.local-only.candidate.jsonl'
SH='9c7c7d7bd762241097c8d8ea72ee693249cdf9fcce502f8028f6c21748f8d970'
OUT=BASE/'root120-126-crossreview-local-v1'
assert sha(SOURCE.read_bytes())==SH and sha(JOBS.read_bytes())==EXPECTED
jobs=list(map(json.loads,JOBS.read_text(encoding='utf-8').splitlines()));rr=list(map(json.loads,SOURCE.read_text(encoding='utf-8').splitlines()))
assert len(rr)==2
def fullops(w,ops):
 for o in ops:
  assert sha(w)==o['before_body_sha256'];p=o['apply_current_offset'];assert w[p:p+len(o['before'])]==o['before'];w=w[:p]+o['after']+w[p+len(o['before']):];assert sha(w)==o['after_body_sha256']
 return w
def diffcheck(a,b,diff):
 lines=diff.splitlines();assert lines[0].startswith('--- ') and lines[1].startswith('+++ ')
 check=''.join(difflib.unified_diff(a.splitlines(keepends=True),b.splitlines(keepends=True),fromfile=lines[0][4:],tofile=lines[1][4:]));assert check==diff
out=[]
for line,r in enumerate(rr,1):
 n=r['upload_source_line_one_based'];job=jobs[n-1];original=job['prompt'].split('原文：\n',1)[1];new=r['body_raw']
 assert n in [120,126] and original==r['original_body'] and sha(original)==r['original_body_sha256']==job['metadata']['teacher_body_sha256'];assert objsha(job)==r['source_job_sha256'];assert r['source_grade']==job['metadata']['source_grade']
 p=Path(r['prior_candidate_file']);p=p if p.is_absolute() else ROOT/p
 if not p.exists():p=BASE/r['prior_candidate_file']
 assert sha(p.read_bytes())==r['prior_candidate_file_sha256'];prior=json.loads(p.read_text(encoding='utf-8').splitlines()[r['prior_candidate_line']-1]);before=prior['body_raw'];assert prior['parent_document_id']==r['parent_document_id'] and sha(before)==r['prior_candidate_body_sha256']
 assert fullops(original,r['operations'])==new and sha(new)==r['body_raw_sha256']
 w=before
 for o in r['operations_from_prior']:
  assert sha(w)==o['before_sha256'] and w.count(o['old'])==o['count'];w=w.replace(o['old'],o['new']);assert sha(w)==o['after_sha256']
 assert w==new and len(r['operations_from_prior'])==1
 diffcheck(original,new,r['full_unified_diff']);diffcheck(before,new,r['full_unified_diff_from_prior'])
 assert not any(t in new for t in TAGS) and '\r' not in new
 if n==120:
  quotes=['孙悟空保唐僧西天取经回来之后','因为这次来到某地，吃到了好吃的水果和其他的东西','他偷偷地走进去，把人都给定住了','还喝起了酒']
  reason='文首既有取经经历，末收窄到这次某地所吃，撤去首次人间/首次水果的无据广称；中段刚来可指本次刚到，不再宣此前从未来过。没有删除偷食饮酒或重造伦理结尾，也没添加失忆/异世界解释。'
 else:
  quotes=['大儿子不是没有钱','很愿意给自己花那么多钱','就不愿意给自己的父亲治病了','你们应该去看看老父亲']
  reason='原大儿非没钱并买自己衣食，怎么愿意在此句造成语病；很愿意保自用钱与拒父的原对照，没有变有钱/工作/考学三个借口或添加孝顺行动。'
 assert all(q in new for q in quotes)
 out.append({'source_line':n,'legacy_id':r['legacy_id'],'parent_document_id':r['parent_document_id'],'source_grade':r['source_grade'],'source_file':str(SOURCE.relative_to(ROOT)),'source_file_sha256':SH,'source_row_line':line,'source_row_canonical_sha256':objsha(r),'original_body_sha256':sha(original),'prior_body_sha256':sha(before),'current_body_sha256':sha(new),'original_body':original,'prior_body':before,'current_body':new,'reviewer':'legacy_review AI, independent of root final localized followup but author of prior copyedit base; not human/expert','reviewer_wrote_prior_version':True,'root_previously_read_prior_full_original_and_edit':True,'not_claimed_fully_independent_of_whole_prose':True,'review_scope':'root final one-change operation plus actual complete original/prior/current reading and trajectory preservation','decision':'faithful_local_followup_accept','reason':reason,'literal_current_evidence':[{'quote':q,'start':new.index(q),'end':new.index(q)+len(q)} for q in quotes],'all_source_job_grade_and_body_hashes_match':True,'complete_original_to_current_operations_replayed':True,'actual_prior_to_current_single_operation_replayed':True,'both_full_diffs_independently_recomputed_match':True,'unchanged_parent_count':1,'new_parent_count':0,'course_content_final_approval':False,'query_privacy_global_split_and_codec_pass':False,'local_only':True,'not_for_gpu_or_external_upload':True,'training_ready':False,'deployment':False,'reviewed_at':datetime.now().astimezone().isoformat()})
OUT.mkdir(exist_ok=False)
p=OUT/'reviews.actual2.local-only.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
 for r in out:f.write(canon(r)+'\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p.read_bytes()),'rows':len(out),'accepted_local_followups':len(out),'new_parents':0,'training_ready':False}))
