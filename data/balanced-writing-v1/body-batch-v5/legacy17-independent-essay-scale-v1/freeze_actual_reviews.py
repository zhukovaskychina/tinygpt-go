"""Freeze an authored full-text AI review; integrity checks do not decide semantics."""
import json, hashlib, difflib
from pathlib import Path
from datetime import datetime
from collections import Counter

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
SRC = ROOT / 'data/balanced-writing-v1/body-batch-v5/legacy-minor18-editor-v1'
sha = lambda b: hashlib.sha256(b).hexdigest()
canon = lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
objsha = lambda v: sha(canon(v).encode())
read = lambda p: [json.loads(s) for s in p.read_text(encoding='utf8').splitlines() if s]
expected = {'bodies.actual17.candidate.jsonl':'7711f74514fcd73b8d67b1cc93fc4b7f7981c64702040b0a2bc0a7003f8a7e82',
 'edit-receipts.actual17.jsonl':'62d18e9800b9c512d322158fbd743cf77f588fd86d1a9b347b0e85eecbe3aa30',
 'query-variants.actual34.candidate.jsonl':'5ab1693f4d34af2da6fd1382ef9722a7a4408e71b925bab0b56a7c5cddbce6b8'}
for n,h in expected.items(): assert sha((SRC/n).read_bytes()) == h
policy = ROOT/'data/balanced-writing-v1/scope-v2/contract.json'
assert sha(policy.read_bytes())=='9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd'
bodies=read(SRC/'bodies.actual17.candidate.jsonl'); receipts=read(SRC/'edit-receipts.actual17.jsonl'); queries=read(SRC/'query-variants.actual34.candidate.jsonl')
decisions=read(OUT/'authored-decisions.json') if False else json.loads((OUT/'authored-decisions.json').read_text(encoding='utf8'))
bm={x['parent_document_id']:x for x in bodies};dm={x['parent']:x for x in decisions}
assert len(bm)==len(dm)==len(receipts)==17 and len(queries)==34
names=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf8'))['forbidden_entities']
markers=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
keys=['topic_alignment','age_appropriate','perspective_consistent','causal_coherence','numbers_consistent','complete_ending','no_repetition','language_correct','facts_constraints','privacy_safe','genre_appropriate']
timestamp=datetime.now().astimezone().isoformat(timespec='seconds')
results=[];qresults=[];audit=[]
for seq,r in enumerate(receipts,1):
 p=r['parent_document_id']; b=bm[p]; d=dm[p]; old=r['body_before']; new=r['body_after']
 assert new==b['body'] and old==b['body_before']
 assert sha(old.encode())==r['body_before_sha256']==b['body_before_sha256']
 assert sha(new.encode())==r['body_sha256']==b['body_sha256']
 assert r['grade']==b['grade'] and r['artifact_scope']==b['artifact_scope']
 actual_source=ROOT/r['source_file']; actual_review=ROOT/r['source_review_file']
 assert sha(actual_source.read_bytes())==r['source_file_sha256']
 assert sha(actual_review.read_bytes())==r['source_review_file_sha256']
 source=next(x for x in read(actual_source) if x['document_id']==p)
 prior=next(x for x in read(actual_review) if x['document_id']==p)
 assert source==r['source_row'] and objsha(source)==r['source_row_sha256']
 assert prior==r['parent_review'] and objsha(prior)==r['source_review_row_sha256']
 assert source['body']==old and source['grade']==b['grade']
 replay=old
 for op in r['editing_operations']:
  a,z=op['start_in_previous_text'],op['end_in_previous_text']; assert replay[a:z]==op['before']
  replay=replay[:a]+op['after']+replay[z:]
 assert replay==new
 diff=[{'tag':t,'before_start':a,'before_end':z,'after_start':c,'after_end':e,'before':old[a:z],'after':new[c:e]} for t,a,z,c,e in difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes() if t!='equal']
 assert diff==r['complete_character_diff']
 literal=[]
 for quote in d['quotes']:
  a=new.index(quote);literal.append({'quote':quote,'start':a,'end':a+len(quote)})
 qs=[q for q in queries if q['parent_document_id']==p];assert len(qs)==2
 for q in qs:
  assert q['body']==new and q['body_sha256']==b['body_sha256'] and sha(q['final_query'].encode())==q['final_query_sha256']
 text=new+''.join(q['final_query'] for q in qs)
 assert not any(m in text for m in markers) and not any(n in text for n in names)
 footer=[]
 for op in r['editing_operations']:
  if op['operation']=='append':
   ev=op['source_card_literal_evidence'];assert ev in r['source_card']['content_brief'] and new.endswith(op['after'])
   footer.append({'body_literal':op['after'],'source_card_literal':ev,'source_card_sha256':objsha(r['source_card'])})
 rubric={k:k not in d.get('rubric_false',[]) for k in keys}
 common={'document_id':b['document_id'],'parent_document_id':p,'original_work_id':p,'grade':b['grade'],'grade_basis':'source synthetic writing/reading target, not narrator age','actual_genre':b['actual_genre'],'artifact_scope':b['artifact_scope'],'split':b['split'],'title':b['title'],'body_sha256':b['body_sha256'],'body_sha_policy':'exact edited single-line body UTF8','body_before_sha256':b['body_before_sha256'],'candidate_file_sha256':expected['bodies.actual17.candidate.jsonl'],'candidate_row_sha256':objsha(b),'edit_receipt_file_sha256':expected['edit-receipts.actual17.jsonl'],'edit_receipt_row_sha256':objsha(r),'source_file':r['source_file'],'source_file_sha256':r['source_file_sha256'],'source_row_sha256':r['source_row_sha256'],'source_review_file_sha256':r['source_review_file_sha256'],'source_review_row_sha256':r['source_review_row_sha256'],'scope_policy_sha256':sha(policy.read_bytes()),'reviewer':'Codex /root/essay_scale AI; independent of legacy_review editor and Qwen generator, not blind/human/expert certification','independent_of_editor':True,'independent_of_teacher':True,'reviewed_full_original_and_edited_body':True,'reviewed_complete_edit_operations':True,'reviewed_both_actual_queries':True,'reviewed_at':timestamp,'new_independent_works_created':0,'training_ready':False,'deployment':False}
 result={**common,'sequence':seq,'decision':d['decision'],'body_review_pass':d['decision']=='accept','rubric':rubric,'reason':d['reason'],'literal_evidence':literal,'issues':[] if d['decision']=='accept' else [{'key':k,'reason':d['reason'],'literal_evidence':literal} for k in d.get('rubric_false',[])],'fragment_only':'片段' in b['artifact_scope'],'complete_for_declared_scope':True,'footer_provenance':footer,'application_format_note':'single-line content and footer review; formal line layout and Go stop are separate pending checks' if footer else None,'source_original_decision_unchanged':prior['decision'],'plot_independence':'pending cross-corpus review; parent identity is not plot proof','student_go_stop_observed':False}
 results.append(result)
 for q in qs:
  qresults.append({**common,'query_id':q['query_id'],'variant':q['variant'],'final_query':q['final_query'],'final_query_sha256':q['final_query_sha256'],'query_source_file_sha256':expected['query-variants.actual34.candidate.jsonl'],'query_source_row_sha256':objsha(q),'query_decision':'accept','query_review_pass':True,'body_review_pass':result['body_review_pass'],'body_decision':d['decision'],'reason':'实际全文与问法匹配；泛问为开放写作请求，允许其他合格答案；细问只取成文明确情境，不要求未完成事项。正文独立质量结论另列，不因query相符放行minor正文。','literal_body_support':literal})
 audit.append({'parent_document_id':p,'body_sha256':b['body_sha256'],'original_source_row_verified':True,'prior_receipt_row_verified':True,'actual_full_diff_verified':True,'operation_reconstruction_verified':True,'query_rows_and_sha_verified':2,'literal_review_evidence_verified':len(literal),'forbidden_markers':0,'heldout_names':0,'evidence_check_is_not_semantic_judge':True})
deferred=read(SRC/'deferred.actual1.jsonl');assert len(deferred)==1 and deferred[0]['parent_document_id']=='body-v5-5-030' and 'body-v5-5-030' not in bm
def write(name,rows):
 with (OUT/name).open('x',encoding='utf8',newline='\n') as f:
  for x in rows:f.write(canon(x)+'\n')
 return sha((OUT/name).read_bytes())
outputs={n:write(n,r) for n,r in [('reviews.actual17.jsonl',results),('query-reviews.actual34.jsonl',qresults),('integrity-audit.actual17.jsonl',audit)]}
accepted=[r for r in results if r['decision']=='accept']
summary={'finished_at':timestamp,'source_files':expected,'independent_fulltext_reviewed':17,'body_decisions':dict(Counter(r['decision'] for r in results)),'query_decisions':dict(Counter(r['query_decision'] for r in qresults)),'accepted_body_scope_counts':dict(Counter(r['artifact_scope'] for r in accepted)),'accepted_complete_work_scopes':sum(not r['fragment_only'] for r in accepted),'accepted_G4_G6_complete_narrative_descriptive':sum(r['grade'] in [4,5,6] and r['artifact_scope']=='完整叙事/描写习作' for r in accepted),'deferred_parent_not_readmitted':'body-v5-5-030','new_independent_works_created':0,'original_100_decisions_unchanged':True,'query_accept_does_not_override_body_minor':True,'training_ready':False,'deployment':False,'outputs':outputs,'authored_decisions_sha256':sha((OUT/'authored-decisions.json').read_bytes()),'review_script_sha256':sha(Path(__file__).read_bytes())}
with (OUT/'summary.json').open('x',encoding='utf8') as f:f.write(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(summary,ensure_ascii=False,indent=2))
