"""Evidence-only receipt builder: manual full-body decisions must exist for every parent."""
from pathlib import Path
from datetime import datetime
from collections import Counter
import json,hashlib
BASE=Path('data/balanced-writing-v1/final-query-authoring337-final-v2')
OUT=Path(__file__).parent
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
digest=lambda b:hashlib.sha256(b).hexdigest()
objsha=lambda v:digest(canonical(v).encode())
files={}
def source(path,expected):
 p=Path(path);key=str(p.resolve())
 if key not in files:
  b=p.read_bytes();rows=[json.loads(x) for x in b.decode('utf-8-sig').splitlines() if x.strip()]
  files[key]={'path':str(p),'sha256':digest(b),'bytes':len(b),'rows':rows,'by_sha':{objsha(r):r for r in rows}}
 s=files[key];assert s['sha256']==expected,(path,'file_sha_mismatch');return s
manifest=json.loads((BASE/'manifest.json').read_text())
plan=source(manifest['source_plan'],manifest['source_input_sha256'])
notes={}
for n in ['manual-notes-201-250.txt','manual-notes-251-300.txt','manual-notes-301-337.txt']:
 for line in (OUT/n).read_text().splitlines():
  seq,decision,quote,reason=line.split('|',3);seq=int(seq)
  assert seq not in notes and decision in ('PP','PF','FP','FF');notes[seq]=(decision,quote,reason)
assert set(notes)==set(range(201,338))
inputs=[];allrows=[]
for x in manifest['independent_review_inputs'][-3:]:
 s=source(x['path'],x['sha256']);inputs.append({k:s[k] for k in ['path','sha256','bytes']});allrows.extend(s['rows'])
assert len(allrows)==137 and [r['sequence'] for r in allrows]==list(range(201,338))
parents=[];variants=[];body_findings=[]
for r in allrows:
 seq=r['sequence'];decision,quote,reason=notes[seq];full=r['source_full_input']
 assert objsha(full)==r['source_full_input_sha256']
 assert r['source_input_file_sha256']==plan['sha256'] and r['source_full_input_sha256'] in plan['by_sha']
 body=r['body'];assert digest(body.encode())==r['body_sha256']==full['body_sha256']
 assert full['body']==body and quote in body,(seq,'manual_quote_not_in_body',quote)
 for k in ['grade','genre','artifact_scope','parent_document_id']:
  fk='original_work_id' if k=='parent_document_id' else k
  assert r[k]==full[fk],(seq,k)
 bsrc=full['source_body'];bs=source(bsrc['path'],bsrc['sha256']);assert len(bs['rows'])==len(bs['by_sha'])
 assert bsrc['row_sha256'] in bs['by_sha'],(seq,'source_body_row_missing')
 brow=bs['by_sha'][bsrc['row_sha256']]
 # Body sources include prior independent input rows and final edited candidates.
 source_text=brow.get('body',brow.get('edited_body',brow.get('raw_text')))
 source_transform='exact_body'
 if source_text!=body:
  assert isinstance(source_text,str) and ''.join(x.strip() for x in source_text.replace('\r','').split('\n') if x.strip())==body,(seq,'source_body_text_diff')
  source_transform='raw_text_nonempty_lines_stripped_and_joined_no_other_changes'
 review=full['source_body_review'];rv=source(review['path'],review['sha256']);assert review['row_sha256'] in rv['by_sha']
 prior=next(x for x in manifest['source_v1_blocks'] if int(Path(x['path']).name.split('-')[1])<=seq<=int(Path(x['path']).name.split('-')[2].split('.')[0]))
 pv=source(prior['path'],prior['sha256']);assert r['source_v1_candidate_row_sha256'] in pv['by_sha']
 rec={'sequence':seq,'parent_document_id':r['parent_document_id'],'document_id':r['document_id'],'original_work_id':r['original_work_id'],
      'grade':r['grade'],'genre':r['genre'],'artifact_scope':r['artifact_scope'],'title':r['title'],'split':r['split'],
      'body':body,'body_sha256':r['body_sha256'],'input_row_sha256':objsha(r),'source_full_input_sha256':r['source_full_input_sha256'],
      'source_body':bsrc,'source_body_review':review,'source_body_transform':source_transform,'source_body_actual_text_sha256':digest(source_text.encode()),'source_v1_candidate_row_sha256':r['source_v1_candidate_row_sha256'],
      'scope_policy_sha256':full['scope_policy_sha256'],'full_body_read':True,'both_actual_queries_read':True,'source_sha_chain_verified':True,
      'reviewer':'Codex /root/legacy_review; independent of query author /root/essay_scale',
      'review_scope':'query-to-body semantic alignment; does not certify all body factual claims, formal letter layout or student capability',
      'manual_evidence_quote':quote,'manual_semantic_reason':reason,'query_variants':[],
      'body_re_review_required':seq==324,'training_ready':False,'deployment':False}
 for i,v in enumerate(r['query_variants']):
  assert v['variant']==['open_title','grounded_context'][i]
  assert digest(v['final_query'].encode())==v['final_query_sha256']
  for e in v['literal_body_evidence']:
   assert e['quote'] in body
   for at in e['occurrences']:assert body[at['start']:at['end']]==e['quote']
  ok=decision[i]=='P'
  finding=[];suggestion=None
  if seq==265 and i==1:
   finding=[{'type':'location_ambiguity','severity':'minor_revision_required','query_quote':'在垃圾袋中留下集体画作','body_quote':quote,'reason':'容易读成把画留在垃圾袋；正文先取出平铺，最后卷入书包保存。'}]
   suggestion='写一篇春游收尾的小事，写我从垃圾袋中取出并保留集体画作，再按现场标识分类处理其他物品。'
  if seq==324 and i==0:
   finding=[{'type':'title_central_action_not_shown','severity':'minor_revision_required','query_quote':'把作品留下来的美术老师','body_quote':'你可以在这张纸上继续尝试，看看能不能让这处颜色更加生动。','reason':'正文写指出颜色优点、鼓励探索，未明确写老师把作品留下来；另有同纸/另一纸衔接待复核，不能靠标题补事实。'}]
   suggestion='写一篇题为《鼓励我再试的美术老师》的写人作文。'
  x={'sequence':seq,'parent_document_id':r['parent_document_id'],'grade':r['grade'],'genre':r['genre'],'artifact_scope':r['artifact_scope'],
     'query_id':v['query_id'],'variant':v['variant'],'final_query':v['final_query'],'final_query_sha256':v['final_query_sha256'],
     'source_candidate_variant_row_sha256':objsha(v),'input_row_sha256':objsha(r),'body_sha256':r['body_sha256'],
     'query_review_pass':ok,'verdict':'accept_query' if ok else 'minor_query_revision_required',
     'manual_body_quote':quote,'semantic_reason':reason,'findings':finding,'suggested_query_for_new_version_only':suggestion,
     'body_re_review_required':seq==324,'training_ready':False,'deployment':False}
  if i==0 and ok:x['open_prompt_reason']='开放题只限定文种或题意，当前正文构成一种可成立的完成；不把同题不同作文当事实冲突。'
  if seq in (315,318):x['fiction_scope_note']='此处是可虚构的阅读经历作文，非原著事实问答；优先选已明确虚构的grounded版本，不据此认证所提书名/情节真实存在。'
  rec['query_variants'].append(x);variants.append(x)
 parents.append(rec)
 if seq==324:
  body_findings.append({'sequence':seq,'parent_document_id':r['parent_document_id'],'body_sha256':r['body_sha256'],
    'grade':r['grade'],'genre':r['genre'],'artifact_scope':r['artifact_scope'],'body':body,
    'type':'instruction_action_transition_inconsistency','severity':'body_re_review_required','confidence':'high for text mismatch; intent/repair not assumed',
    'verbatim_evidence':['你可以在这张纸上继续尝试，看看能不能让这处颜色更加生动。','按照老师的建议，在另一张纸上重新尝试'],
    'judgment':'建议在同一张纸继续，叙述却以按照建议引出另一张纸重试；是否应写先在另一张试色再改原作需原卡/作者复核，不能本轮静默修。标题保留作品的动作也未明确出现。',
    'query_grounded_content_still_supported':True,'training_ready':False,'deployment':False})
def write(n,v):
 q=OUT/n
 with q.open('x',encoding='utf-8',newline='\n') as f:
  for r in v:f.write(canonical(r)+'\n')
 return digest(q.read_bytes())
outputs={}
for n,rows in [('parents.actual137.reviews.jsonl',parents),('variants.actual274.reviews.jsonl',variants),('body-new-findings.actual1.jsonl',body_findings)]:outputs[n]=write(n,rows)
for lo,hi in [(201,250),(251,300),(301,337)]:
 n=f'reviews-{lo:03}-{hi:03}.jsonl';outputs[n]=write(n,[r for r in parents if lo<=r['sequence']<=hi])
source_receipts=[{k:s[k] for k in ['path','sha256','bytes']} for s in files.values()]
outputs['source-sha-verification.jsonl']=write('source-sha-verification.jsonl',source_receipts)
summary={'finished_at':datetime.now().astimezone().isoformat(timespec='seconds'),'reviewed_parents':len(parents),'reviewed_variants':len(variants),
 'full_bodies_read':137,'source_sha_verified_parents':137,'input_files':inputs,'author_manifest_sha256':digest((BASE/'manifest.json').read_bytes()),
 'variant_verdicts':dict(Counter(x['verdict'] for x in variants)),
 'by_variant':{v:dict(Counter(x['verdict'] for x in variants if x['variant']==v)) for v in ['open_title','grounded_context']},
 'both_query_variants_accepted_parents':sum(all(x['query_review_pass'] for x in r['query_variants']) for r in parents),
 'query_minor_parent_sequences':[265,324],'new_body_re_review_parent_sequences':[324],
 'body_grounded_pass_is_not_body_clearance':True,'formal_letter_layout_certified':False,'same_title_multiple_valid_works_allowed':True,
 'grade_counts':dict(Counter(r['grade'] for r in parents)),'scope_counts':dict(Counter(r['artifact_scope'] for r in parents)),
 'body_or_query_candidate_edits':0,'gpu_calls':0,'teacher_source_edits':0,'training_ready':False,'deployment':False,
 'source_files':source_receipts,'outputs':outputs}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in summary.items() if k not in ('source_files','input_files')},ensure_ascii=False,indent=2))
