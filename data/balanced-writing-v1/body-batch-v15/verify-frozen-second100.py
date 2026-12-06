import copy,hashlib,importlib.util,json,pathlib
B=pathlib.Path(__file__).parent
spec=importlib.util.spec_from_file_location('freeze',B/'freeze_second100.py');f=importlib.util.module_from_spec(spec);spec.loader.exec_module(f)
O=B/'1501-1600-frozen-v1';r=lambda n:list(map(json.loads,(O/n).read_text(encoding='utf8').splitlines()))
cards,jobs,hashes,questions=[r(n) for n in ['cards.actual100.jsonl','jobs.body.jsonl','job-input-hashes.actual100.jsonl','student-questions.actual100.candidate.jsonl']]
for c,j,h,q in zip(cards,jobs,hashes,questions):
    f.contract(j);assert f.SHA(f.CAN(c))==h['card_sha256']==q['source_card_sha256']==j['metadata']['source_card_sha256']
    assert f.SHA(f.CAN(j))==h['job_sha256'] and f.SHA(f.CAN({k:j[k] for k in ['system','prompt']}))==h['input_sha256']
    assert j['id']==q['parent_document_id']==c['original_work_id'];assert f.SHA(q['final_question'])==q['final_question_sha256']
    for e in q['card_literal_evidence']:assert c['content_brief'][e['start']:e['end']]==e['quote']
    assert not q['query_review_pass'] and q['actual_body_sha256'] is None
    assert not any(t in q['final_question'] for t in f.MARKERS+f.NAMES)
tests=[]
def rejected(name,job):
    try:f.contract(job)
    except (AssertionError,ValueError):tests.append(dict(name=name,rejected=True));return
    raise AssertionError(name+' survived')
for kind in ['reading_reflection','direct_document']:
    b=copy.deepcopy(next(j for j in jobs if j['metadata']['writing_subtype']==kind));b['system']=f.CREATIVE_SYSTEM;rejected('wrong_mode_'+kind,b)
b=copy.deepcopy(jobs[0]);b['system']='严格输出唯一JSON对象。';rejected('json_plain_conflict',b)
b=copy.deepcopy(next(j for j in jobs if j['metadata']['writing_subtype']=='reading_reflection'));b['prompt']+='必须先误解再纠正。';rejected('forced_reversal',b)
b=copy.deepcopy(f.CONTROL_GAME_JOB);b['prompt']='请写一篇记叙作品，围绕这次经历：'+b['metadata']['content_brief']+'只输出正文纯文本。';rejected('game_misrouted_narrative',b)
b=copy.deepcopy(next(j for j in jobs if j['metadata']['writing_subtype']=='reading_reflection'));b['prompt']+='必须引用未给出的原文原句。';rejected('synopsis_fake_original_quote',b)
b=copy.deepcopy(f.CONTROL_GAME_JOB);b['prompt']+='未给图样时先说明自创图上布局再举例。';rejected('nonmap_game_unconditional_layout',b)
b=copy.deepcopy(next(j for j in jobs if j['metadata']['genre']=='应用文'));b['prompt']+='把读者年级当作作者年级写入文书。';rejected('reader_grade_as_author_grade',b)
summary=dict(actual_whole_job_checks=len(jobs),actual_identity_question_evidence_checks=len(questions),negative_controls=tests,independent_semantic_approval=False,body_hashes_unknown=True,training_ready=False,deployment=False,source_manifest_sha256=f.SHA((O/'manifest.json').read_bytes()),script_sha256=f.SHA(pathlib.Path(__file__).read_bytes()))
(B/'1501-1600-frozen-verification.actual.json').open('x',encoding='utf8').write(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
print('100 positive checks +',len(tests),'negative controls; questions remain independently unreviewed')
