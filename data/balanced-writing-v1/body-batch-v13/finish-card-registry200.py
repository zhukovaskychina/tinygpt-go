import collections,datetime,hashlib,json,pathlib
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
S=lambda x:hashlib.sha256(x).hexdigest()
cards=[];sources={}
for d in ['1001-1100-frozen-v1','1101-1200-frozen-v1']:
    for n in ['cards.actual100.jsonl','jobs.body.jsonl','student-questions.actual100.candidate.jsonl','manifest.json']:
        p=B/d/n;sources[str(p.relative_to(ROOT)).replace('\\','/')]=S(p.read_bytes())
    cards+=list(map(json.loads,(B/d/'cards.actual100.jsonl').read_text(encoding='utf8').splitlines()))
assert len(cards)==len({c['id'] for c in cards})==len({c['original_work_id'] for c in cards})==200
assert collections.Counter(c['grade'] for c in cards)=={4:50,5:60,6:90}
assert collections.Counter(c['genre'] for c in cards)=={'记叙':70,'写人':38,'写景':34,'状物':26,'想象':22,'应用文':10}
approaches=collections.Counter(c['reflection_approach'] for c in cards if c['writing_subtype']=='reading_reflection')
assert sum(approaches.values())==20 and len(approaches)==12
out=B/'cards200-registry-v1';out.mkdir(exist_ok=False)
p=out/'registry.actual200.jsonl';p.write_text(''.join(C(x)+'\n' for x in cards),encoding='utf8',newline='\n')
r=dict(created_at=datetime.datetime.now().astimezone().isoformat(),card_count=200,grade_counts=dict(collections.Counter(str(c['grade']) for c in cards)),genre_counts=dict(collections.Counter(c['genre'] for c in cards)),reading_reflection_targets=20,reading_approach_counts=dict(approaches),reading_is_synopsis_expression_not_fulltext_comprehension=True,direct_document_targets=10,ordinary_fantasy_targets=170,game_introduction_targets=0,scope_counts=dict(collections.Counter(c['artifact_scope'] for c in cards)),actual_teaching_targets=dict(collections.Counter(c['actual_teaching_target'] for c in cards)),source_files=sources,registry_sha256=S(p.read_bytes()),body_approval_count=None,independent_completed_work_count=None,planned_G4_6_targets=200,planned_targets_are_not_complete_prose_certification=True,readiness='Card-only registry; parent-owned actual prose receipts are neither overwritten nor summed here.',questions_independent_pass=False,gpu_calls_by_card_author=0,student_training_performed=False,global_essay_course_coefficient_unchanged=True,training_ready=False,deployment=False)
(out/'summary.json').write_text(json.dumps(r,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf8')
print('registrySHA',S(p.read_bytes()));print('summarySHA',S((out/'summary.json').read_bytes()));print('counts',r['grade_counts'],r['genre_counts'],'reading approaches',len(approaches))
