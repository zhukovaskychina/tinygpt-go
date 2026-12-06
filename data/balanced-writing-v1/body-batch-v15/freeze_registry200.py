import collections,datetime,hashlib,json,pathlib
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
can=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
rows=lambda p:[json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
cards=[];sources={}
for folder in ['1401-1500-frozen-v1','1501-1600-frozen-v1']:
 d=B/folder;m=json.loads((d/'manifest.json').read_text(encoding='utf8'))
 for n,s in m['outputs'].items():assert sha(d/n)==s
 c=rows(d/'cards.actual100.jsonl');j=rows(d/'jobs.body.jsonl');q=rows(d/'student-questions.actual100.candidate.jsonl')
 for x,y,z in zip(c,j,q):
  assert x['original_work_id']==y['id']==z['parent_document_id'] and not z['query_review_pass'] and z['actual_body_sha256'] is None
 cards+=c
 for name in ['cards.actual100.jsonl','jobs.body.jsonl','student-questions.actual100.candidate.jsonl','manifest.json']:
  p=d/name;sources[str(p.relative_to(ROOT)).replace('\\','/')]=sha(p)
assert len(cards)==len({x['id'] for x in cards})==len({x['original_work_id'] for x in cards})==200
assert collections.Counter(x['grade'] for x in cards)=={4:50,5:60,6:90}
assert collections.Counter(x['genre'] for x in cards)=={'记叙':70,'写人':38,'写景':34,'状物':26,'想象':22,'应用文':10}
assert len({(x['title'],x['content_brief']) for x in cards})==200
out=B/'cards200-registry-v1';out.mkdir(exist_ok=False)
p=out/'registry.actual200.jsonl'
with p.open('x',encoding='utf8',newline='\n') as f:f.write(''.join(can(x)+'\n' for x in cards))
summary=dict(created_at=datetime.datetime.now().astimezone().isoformat(),card_count=200,grade_counts=dict(collections.Counter(str(x['grade']) for x in cards)),genre_counts=dict(collections.Counter(x['genre'] for x in cards)),scope_counts=dict(collections.Counter(x['artifact_scope'] for x in cards)),actual_teaching_targets=dict(collections.Counter(x['actual_teaching_target'] for x in cards)),reading_approach_counts=dict(collections.Counter(x['reflection_approach'] for x in cards if x['writing_subtype']=='reading_reflection')),reading_reflection_targets=20,direct_document_targets=10,ordinary_fantasy_targets=170,game_introduction_targets=0,reading_is_synopsis_expression_not_fulltext_comprehension=True,planned_G4_6_targets=200,planned_targets_are_not_complete_prose_certification=True,body_approval_count=None,independent_completed_work_count=None,questions_independent_pass=False,global_essay_course_coefficient_unchanged=True,gpu_calls_by_card_author=0,student_training_performed=False,training_ready=False,deployment=False,readiness='Card-only registry; parent-owned actual prose receipts are neither overwritten nor summed here.',source_files=sources,registry_sha256=sha(p))
with (out/'summary.json').open('x',encoding='utf8') as f:json.dump(summary,f,ensure_ascii=False,sort_keys=True,indent=2);f.write('\n')
print(json.dumps(dict(registry_sha256=sha(p),summary_sha256=sha(out/'summary.json'),grade_counts=summary['grade_counts'],genre_counts=summary['genre_counts'],reading_focus_count=len(summary['reading_approach_counts']),frozen_file_references_verified=len(sources),training_ready=False),ensure_ascii=False,indent=2))
