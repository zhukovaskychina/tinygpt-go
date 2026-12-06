"""CPU mechanical contracts only, following explicit no-content-audit directive."""
import argparse,collections,csv,datetime,hashlib,importlib.util,json,pathlib
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
CAN=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
SHA=lambda x:hashlib.sha256(x.encode('utf8') if isinstance(x,str) else x).hexdigest()
ROWS=lambda p:[json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
SPEC=importlib.util.spec_from_file_location('prior_contract',B.parent/'body-batch-v15/freeze_first100.py')
F=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(F)
def main():
 p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--start',type=int,required=True);p.add_argument('--out',required=True);args=p.parse_args()
 source=B/args.source;rr=list(csv.DictReader(source.open(encoding='utf8'),delimiter='\t'));count=len(rr)
 assert count in [86,100,200,400]
 assert all(set(x)=={'grade','genre','writing_subtype','reflection_approach','title','content_brief'} for x in rr)
 assert all(40<=len(x['content_brief'])<=180 and x['title'] and x['writing_subtype'] for x in rr)
 assert collections.Counter(int(x['grade']) for x in rr)==({4:21,5:26,6:39} if count==86 else {4:count//100*25,5:count//100*30,6:count//100*45})
 assert collections.Counter(x['genre'] for x in rr)==({'记叙':30,'写人':16,'写景':15,'状物':11,'想象':9,'应用文':5} if count==86 else {k:v*count//100 for k,v in {'记叙':35,'写人':19,'写景':17,'状物':13,'想象':11,'应用文':5}.items()})
 assert len({(x['title'],x['content_brief']) for x in rr})==len({x['content_brief'] for x in rr})==count
 # Exact identity check only. No near-neighbor retrieval, fulltext judgment or content edits.
 previous=[];files={}
 oldpaths=[B.parent/z for z in ['body-batch-v5/frozen/cards.frozen.jsonl','body-batch-v7/cards.actual200.jsonl','body-batch-v8/cards.actual200.jsonl','body-batch-v9/cards400-registry-v1/registry.actual400.jsonl']]
 oldpaths += [B.parent/f'body-batch-v{v}/cards200-registry-v1/registry.actual200.jsonl' for v in range(10,17)]
 for first in range(1801,args.start,100):oldpaths.append(B/f'{first}-{first+99}-mechanical-frozen-v1/cards.actual100.jsonl')
 for f in oldpaths:
  z=ROWS(f);previous+=z;files[str(f.relative_to(ROOT)).replace('\\','/')]=dict(rows=len(z),sha256=SHA(f.read_bytes()))
 oldbrief={x.get('content_brief',x.get('brief')) for x in previous};oldid={x.get('id',x.get('source_card_id')) for x in previous}
 exact_old_brief_collisions=[args.start+i for i,x in enumerate(rr) if x['content_brief'] in oldbrief]
 assert not exact_old_brief_collisions
 cards=[];jobs=[];hashes=[];queries=[]
 for seq,x in enumerate(rr,args.start):
  g=int(x['grade']);genre=x['genre'];sub=x['writing_subtype'];read=sub=='reading_reflection'
  assert sub!='game_introduction'
  template=next(c for c in F.FIRST_CARDS if c['grade']==g and c['genre']==genre and (c['writing_subtype']=='reading_reflection')==read)
  c=dict(template,id=f'body-v17-card-{seq:04d}',original_work_id=f'body-v17-plain-{seq:04d}',title=x['title'],content_brief=x['content_brief'],writing_subtype=sub,reflection_approach=x['reflection_approach'])
  assert c['id'] not in oldid
  c.pop('author_nearest_screening_note',None)
  c.update(source_card_provenance='AI-authored task card, not prose',planned_prose_provenance='teacher-generated; not independently audited',independent_card_review_status='not independently audited; stopped by explicit user instruction',independent_content_audit_required=False,author='Codex /root/essay_scale AI task-card author; no content-quality certification',independent_work_proven=False)
  if read:c['actual_teaching_target']='原创故事梗概阅读感受表达（非全文阅读理解）'
  lo,hi=F.POLICY['guidance'][str(g)][genre]
  if read:
   assert c['reflection_approach'] in F.READING_ANGLES
   system=F.READING_SYSTEM
   prompt=f'请为小学{g}年级写一篇阅读感受范例，题目为《{c["title"]}》。原创故事梗概与本次关注：{c["content_brief"]}本篇阅读写法：{F.READING_ANGLES[c["reflection_approach"]]}篇幅参考{lo}至{hi}字，只算正文。自然写出阅读对象、证据和自己的想法。只输出正文纯文本，不重复题目。'
   prefix='我读一个原创故事：';assert c['content_brief'].startswith(prefix)
   material=c['content_brief'][len(prefix):].split('。',1)[0]+'。'
   question=f'请根据这个原创故事梗概写一篇《{c["title"]}》的读后感范例，{F.READING_ANGLES[c["reflection_approach"]]}故事梗概：{material}'
   ev=[dict(quote=material,start=c['content_brief'].index(material),end=c['content_brief'].index(material)+len(material))];kind='story_material_and_reading_focus';mode='synopsis_grounded_varied_reading_response_v3'
  elif genre=='应用文':
   assert sub=='direct_document' and all(t in c['content_brief'] for t in ['虚构','署名','日期'])
   system=F.APPLICATION_SYSTEM
   prompt=f'请直接写出以下虚构文书正稿，供小学{g}年级读者阅读的虚构范例：{c["content_brief"]}直接面向给定受众成文，按事项自然结束，署名日期照题设使用。只输出正文纯文本，允许必要的文种标题、称呼和落款。'
   material=None;question=c['content_brief'];ev=[dict(quote=question,start=0,end=len(question))];kind='given_fictional_document_fields';mode='direct_application_document_v5_reader_author_separated'
  else:
   system=F.CREATIVE_SYSTEM
   prompt=f'请为小学{g}年级写一篇{genre}作品，题目为《{c["title"]}》。具体情境：{c["content_brief"]}写作重点：{F.ANGLES[genre]}篇幅参考{lo}至{hi}字，只算正文；按内容自然分段。只输出正文纯文本，不重复题目。'
   form='原创童话' if genre=='想象' else {'记叙':'虚构记叙文','写人':'虚构写人习作','写景':'虚构写景习作','状物':'虚构状物习作'}[genre]
   material=None;question=f'请写一篇《{c["title"]}》的{form}。';ev=[];kind='open_title_and_form_request';mode='positive_situation_varied_ending_plain_v3'
  base=next(j for j in F.FIRST_JOBS if j['metadata']['grade']==g and j['metadata']['genre']==genre and (j['metadata']['writing_subtype']=='reading_reflection')==read)
  meta=dict(base['metadata'],actual_teaching_target=c['actual_teaching_target'],title=c['title'],content_brief=c['content_brief'],original_work_id=c['original_work_id'],source_card_id=c['id'],source_card_sha256=SHA(CAN(c)),writing_subtype=sub,reflection_approach=c['reflection_approach'],generation_contract=mode,plan_version=17,prose_provenance='teacher-generated; not independently audited',independent_content_audit_required=False,content_audit_status='not independently audited per explicit user instruction',mechanical_gate_only=True)
  job=dict(id=c['original_work_id'],task='writing_body_draft',system=system,prompt=prompt,max_new_tokens=500 if genre=='应用文' else 1100 if g==4 else 1500,temperature=0,metadata=meta)
  F.contract(job)
  assert not any(t in system+prompt+question for t in F.MARKERS+F.NAMES)
  for e in ev:assert c['content_brief'][e['start']:e['end']]==e['quote']
  query=dict(parent_document_id=c['original_work_id'],source_card_id=c['id'],source_card_sha256=SHA(CAN(c)),title=c['title'],grade=g,grade_basis=c['grade_basis'],genre=genre,writing_subtype=sub,reflection_approach=c['reflection_approach'],artifact_scope=c['artifact_scope'],query_author='Codex /root/essay_scale AI source card and natural-question author; not independently audited',final_question=question,final_question_sha256=SHA(question),question_is_teacher_generation_prompt=False,question_kind=kind,original_story_material=material,card_literal_evidence=ev,evidence_is_not_semantic_approval=True,actual_body_sha256=None,actual_body_binding_status='pending actual teacher raw join; no fabricated body hash',query_review_pass=False,independent_query_review_required=False,query_body_pair_review_status='not independently audited; content review stopped per explicit user instruction',prose_provenance='teacher-generated; not independently audited',split='pending parent course freeze',training_ready=False,deployment=False)
  cards.append(c);jobs.append(job);queries.append(query);hashes.append(dict(job_id=job['id'],input_sha256=SHA(CAN({k:job[k] for k in ['system','prompt']})),job_sha256=SHA(CAN(job)),card_sha256=SHA(CAN(c))))
 assert len({j['id'] for j in jobs})==count
 groups=collections.defaultdict(list)
 for q in queries:groups[q['final_question']].append(q['parent_document_id'])
 out=B/args.out;out.mkdir(exist_ok=False);outputs={}
 for name,z in [(f'cards.actual{count}.jsonl',cards),('jobs.body.jsonl',jobs),(f'job-input-hashes.actual{count}.jsonl',hashes),(f'student-questions.actual{count}.candidate.jsonl',queries)]:
  with (out/name).open('x',encoding='utf8',newline='\n') as f:f.write(''.join(CAN(x)+'\n' for x in z))
  outputs[name]=SHA((out/name).read_bytes())
 manifest=dict(frozen_at=datetime.datetime.now().astimezone().isoformat(),sequence_range=[args.start,args.start+count-1],actual_authored_cards=count,actual_jobs=count,actual_unreviewed_student_questions=count,grade_counts=dict(collections.Counter(str(c['grade']) for c in cards)),genre_counts=dict(collections.Counter(c['genre'] for c in cards)),scope_counts=dict(collections.Counter(c['artifact_scope'] for c in cards)),reading_reflection_targets=sum(c['writing_subtype']=='reading_reflection' for c in cards),game_introduction_targets=0,reading_approach_counts=dict(collections.Counter(c['reflection_approach'] for c in cards if c['writing_subtype']=='reading_reflection')),maximum_output_tokens_cap=sum(j['max_new_tokens'] for j in jobs),output_cap_counts=dict(collections.Counter(str(j['max_new_tokens']) for j in jobs)),brief_character_range=[min(len(c['content_brief']) for c in cards),max(len(c['content_brief']) for c in cards)],source_file_sha256=SHA(source.read_bytes()),source_file=str(source.relative_to(ROOT)).replace('\\','/'),mechanical_gate_only=True,content_audit_status='not independently audited per explicit user instruction',independent_content_audit_required=False,nearest_neighbor_review_required=False,semantic_similarity_not_certified=True,exact_old_card_rows=len(previous),exact_old_unique_ids=len(oldid),exact_old_brief_collisions=exact_old_brief_collisions,current_exact_brief_unique=count,exact_identity_source_files=files,final_question_duplicate_groups=[dict(question=k,parents=v) for k,v in groups.items() if len(v)>1],six_marker_occurrences=0,heldout640_name_occurrences=0,actual_teacher_prose_generated_by_this_script=0,actual_prose_quality_unknown=True,body_hashes='pending actual teacher raw',body_approval_count=None,independent_completed_work_count=None,unique_body_parents_must_not_count_renamed_or_rephrased_versions=True,global_essay20_coefficient_unchanged=True,gpu_calls=0,student_training_performed=False,training_ready=False,deployment=False,outputs=outputs,script_sha256=SHA(pathlib.Path(__file__).read_bytes()),system_contract_source_file='data/balanced-writing-v1/body-batch-v15/freeze_first100.py',system_contract_source_sha256=SHA((B.parent/'body-batch-v15/freeze_first100.py').read_bytes()))
 with (out/'manifest.json').open('x',encoding='utf8') as f:f.write(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
 print(json.dumps({k:manifest[k] for k in ['sequence_range','grade_counts','genre_counts','output_cap_counts','maximum_output_tokens_cap','exact_old_card_rows','exact_old_unique_ids','outputs']},ensure_ascii=False,indent=2));print('manifest_sha256',SHA((out/'manifest.json').read_bytes()))
if __name__=='__main__':main()
