import collections,datetime,hashlib,json,pathlib
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
S=lambda x:hashlib.sha256(x).hexdigest()
cards=[];inputs={}
for d in ['801-900-frozen-v1','901-1000-frozen-v1']:
    for name in ['cards.actual100.jsonl','jobs.body.jsonl','student-questions.actual100.candidate.jsonl','manifest.json']:
        p=B/d/name;inputs[str(p.relative_to(ROOT)).replace('\\','/')]=S(p.read_bytes())
    cards+=list(map(json.loads,(B/d/'cards.actual100.jsonl').read_text(encoding='utf8').splitlines()))
assert len(cards)==len({c['id'] for c in cards})==len({c['original_work_id'] for c in cards})==200
assert collections.Counter(c['grade'] for c in cards)=={1:20,2:27,3:33,4:40,5:40,6:40}
out=B/'cards200-registry-v1';out.mkdir(exist_ok=False)
p=out/'registry.actual200.jsonl';p.write_text(''.join(C(c)+'\n' for c in cards),encoding='utf8',newline='\n')
r=dict(created_at=datetime.datetime.now().astimezone().isoformat(),card_count=200,grade_counts=dict(collections.Counter(str(c['grade']) for c in cards)),genre_counts=dict(collections.Counter(c['genre'] for c in cards)),reading_reflection_targets=30,game_introduction_targets=4,scope_counts=dict(collections.Counter(c['artifact_scope'] for c in cards)),source_files=inputs,registry_sha256=S(p.read_bytes()),body_approval_count=None,independent_completed_work_count=None,planned_G4_6_targets=120,readiness='Card-only registry; existing parent-owned actual prose receipts untouched, not counted here.',questions_independent_pass=False,gpu_calls_by_card_author=0,student_training_performed=False,training_ready=False,deployment=False)
(out/'summary.json').write_text(json.dumps(r,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf8')
print(S(p.read_bytes()),S((out/'summary.json').read_bytes()))
