import pathlib,json,hashlib,collections
template=pathlib.Path('out/balanced-course-training-20261203/merge_v11_second100_reviewed91.py').read_text(encoding='utf-8').split('\nfor rel,sha in ')[0]
template=template.replace('body-batch-v11','body-batch-v12').replace('701-800-paired','801-900-paired').replace('03242a08881e34c69aea000410bd3494eefc9d3f5be3175084c87288336e7b07','039f763fc6f9729d58049a1f045d7ec58120fc0d68a4ab5598467d8903c8e718').replace("k not in out and q==x['question']","k not in out and q")
exec(compile(template,__file__,'exec'))
def checked(rel,sha):
 p=B/rel;assert F(p)==sha;return p,read(p)
for rel,sha in [('801-850-root-joint-independent-v1/reviews.actual50.joint.jsonl','33070fdeba4ce428ac7199d5af2a4eadd5b5450435cb7d833f2523f7c782cb64'),('851-900-comprehensive-joint-independent-v1/reviews.actual50.joint.jsonl','21c5c1a4017b8f4a1386619638c906a140dab3a9c98e8bbd2e1e5653fb093e9e')]:
 p,rows=checked(rel,sha)
 for i,r in enumerate(rows,1):
  if r['decision']!='accept':continue
  x=A[r['sequence']];assert r['full_original_input']==x;add(x['sequence'],x['body_raw'],x['question'],p,i,'teacher original independently reviewed',P,x['sequence']-800)
p,rows=checked('801-850-root-editor26-independent-v1/reviews.actual26.joint.jsonl','124a700f0bc3085804156670ed5484b588817c230f3dcd5bf065a56fb0a0cb68')
for i,r in enumerate(rows,1):
 if r['decision']!='accept':continue
 x=r['full_candidate'];e=pathlib.Path(r['source_candidate_file']);assert F(e)==r['source_candidate_file_sha256'];j=r['source_candidate_line'];assert read(e)[j-1]==x;assert H(x['body_raw'])==r['raw_body_sha256'];add(x['sequence'],x['body_raw'],x['question'],p,i,'root editorial independently approved by comprehensive',e,j)
p,rows=checked('851-900-comp29-root-independent-v1/reviews.actual29.joint.jsonl','72299b210846a562f56ed9d5cd8b703580f9187df29391e695f4274d2e26f7cb')
for i,r in enumerate(rows,1):
 if r['decision']!='accept':continue
 x=r['full_comprehensive_candidate'];e=pathlib.Path(r['source_file']);assert F(e)==r['source_sha256'];j=r['source_line'];assert read(e)[j-1]==x;assert H(x['body_after_raw'])==r['body_raw_sha256'];add(x['sequence'],x['body_after_raw'],x['question'],p,i,'comprehensive editorial independently approved by root',e,j)
p,rows=checked('root-followup4-independent-v1/reviews.actual4.joint.jsonl','b7c1e35ea227bcbab44d9c497cc38ed0830b8f0ec51b45d1a211fbf00ac7c61b')
for i,r in enumerate(rows,1):
 assert r['decision']=='accept' and r['independent_new_change_review_pass'] and r['effective_body_review_pass_with_precise_inherited_base'];x=r['full_candidate'];e=pathlib.Path(r['source_candidate_file']);assert F(e)==r['source_candidate_sha256'];j=r['source_candidate_line'];assert read(e)[j-1]==x;assert H(x['body_raw'])==r['raw_body_sha256'];add(x['sequence'],x['body_raw'],x['question'],p,i,'root followup independently approved; unchanged base inherits exact prior non-editor approval',e,j)
holds={842,846,847,854,878,881,893,897};assert len(out)==92 and set(A)-set(out)==holds
assert len({x['parent_document_id'] for x in out.values()})==92
assert sum(x['body_raw_sha256']==x['original_teacher_body_sha256'] for x in out.values())==38
assert {k for k,x in out.items() if x['question']!=A[k]['question']}=={849,853}
for k,title in [(849,'画里的小马带乐乐去山谷'),(853,'书架也想写一本书')]:
 out[k]['source_card_title']=out[k]['title'];out[k]['title']=title;out[k]['selected_title_override']=title;out[k]['source_card_all_details_pass']=False
ns=json.loads(pathlib.Path('out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf-8'))['forbidden_entities'];assert not any(n in m['content'] for x in out.values() for m in x['messages'] for n in ns)
D=B/'801-900-content-and-query-reviewed92-v1';D.mkdir();p=D/'pairs.actual92.content-and-query-reviewed.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for _,x in sorted(out.items())),encoding='utf-8')
m=dict(rows=92,parents=92,original_teacher_bodies=38,edited_bodies=54,question_changes=2,quarantined_sequences=sorted(holds),grade_counts=dict(collections.Counter(x['grade'] for x in out.values())),raw_body_characters=sum(len(x['body_raw']) for x in out.values()),six_task_markers=0,held640_occurrences=0,source_sha256=sources,files={p.name:F(p)},global_independent_plot_and_split_pass=False,student_encoding_and_stop_pass=False,exposure_frozen=False,training_ready=False,deployment=False)
(D/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in m.items() if k!='source_sha256'},ensure_ascii=False))
