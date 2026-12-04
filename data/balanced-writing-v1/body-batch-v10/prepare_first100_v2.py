"""CPU-only candidate plan. No teacher execution. Every output refuses overwrite."""
import collections, csv, datetime, hashlib, json, math, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
BASE = pathlib.Path(__file__).parent
CAN = lambda x: json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
SHA = lambda x: hashlib.sha256(x.encode('utf8') if isinstance(x, str) else x).hexdigest()
SOURCE = BASE / 'cards.401-500.revised-final-v3.tsv'
POLICY_FILE = ROOT / 'data/balanced-writing-v1/scope-v2/contract.json'
POLICY = json.loads(POLICY_FILE.read_text(encoding='utf8'))
POLICY_SHA = SHA(POLICY_FILE.read_bytes())
assert POLICY_SHA == '9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd'
OLD_PATHS = [ROOT / 'data/balanced-writing-v1' / p for p in ['body-batch-v5/frozen/cards.frozen.jsonl','body-batch-v7/cards.actual200.jsonl','body-batch-v8/cards.actual200.jsonl','body-batch-v9/cards400-registry-v1/registry.actual400.jsonl']]
MARKERS = ['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
NAMES = json.loads((ROOT / 'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf8'))['forbidden_entities']
CREATIVE_SYSTEM = '你是小学语文离线写作示范稿编辑。写虚构、适龄、自然具体的作品，人物可用关系称呼或合理虚构姓名，避免真实未成年人身份信息。只输出正文纯文本，可自然分段，不重复题目，不输出JSON、代码围栏、提纲、问答或额外讲解。正文只写本篇的故事、景物或幻想本身，不把编辑要求改写成正文的声明。开头可按内容选动作、话语、所见细节或感受，不统一从天气和光线写起。过去、现在和计划分清，人物关系、物品持有人、位置和已发生动作前后一致。具体常识应可靠，未知事实不装作已知，幻想中的能力明确属于虚构。不能替换姓名复制旧故事，不能以重复总结填篇幅。'
READING_SYSTEM = '你是小学阅读感受示范稿编辑。作品的现实叙述者是正在读书的我，给定材料是原创虚构故事，小兔等角色生活在故事内。开头可写翻页、初读想法或重读发现，先自然说明我在读一个故事，再用故事中的具体细节支持理解和感受的变化。可简要重述所需情节，重点是我如何读懂它，现实中的我不无说明地变成故事角色的朋友。可称一个故事，不假托真实书名、作者、章节或名句；合理虚构角色名须符合故事身份。只输出正文纯文本，自然分段，不重复题目，不输出JSON、提纲、问答或额外讲解。正文不复述编辑规则，不写本篇遵守了哪些要求，不靠重复道理填篇幅。故事中已做、计划和结果未定要分清，感受须由本篇实际细节支撑。'
APPLICATION_SYSTEM = '你是小学实用文书示范稿编辑。按给定虚构情境直接输出面向实际受众的文书正稿，写清事项、必要安排、适当结尾和题设署名日期，允许文种必要的标题和称呼。姓名、身份、班号、日期和安排照给定字段，不擅加身份信息或假称对方已同意。只输出正文纯文本，不输出JSON、提纲、问答、代码围栏或额外说明。不叙述我如何写这份文书，不编创作经过，不把编辑规则写成正文声明；不用故事场景或人物动作作开头。'
ANGLES = {'记叙':'围绕实际经历写人物行动、感受与自然收束，不一律安排失败、反转、获奖或道理。','写人':'通过人物的具体动作、话语和我的观察表现特点，人物要有自己的行动。','写景':'按位置、视线或时间组织具体景物，站位与变化清楚，景物本身构成内容。','状物':'写这件物品的具体表面、形状、使用观察或记忆，细节相互对应。','想象':'写成明确的原创童话或幻想，围绕给定小目标开展情节，并有实际完成或结束的收束。'}

def rows(path):
    return [json.loads(x) for x in path.read_text(encoding='utf8').splitlines()]

def write(path, value, jsonl=True):
    with path.open('x', encoding='utf8', newline='\n') as f:
        f.write(''.join(CAN(x)+'\n' for x in value) if jsonl else json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    return SHA(path.read_bytes())

def load_cards():
    r = list(csv.DictReader(SOURCE.open(encoding='utf8'), delimiter='\t'))
    assert len(r) == 100
    assert collections.Counter(int(x['grade']) for x in r) == {1:10,2:13,3:17,4:20,5:20,6:20}
    assert collections.Counter(x['genre'] for x in r) == {'记叙':35,'写人':19,'写景':17,'状物':13,'想象':11,'应用文':5}
    assert sum(x['writing_subtype']=='reading_reflection' for x in r) == 15
    for x in r:
        assert 40 <= len(x['content_brief']) <= 90
        assert not any(m in x['title']+x['content_brief'] for m in MARKERS)
        assert not any(n in x['title']+x['content_brief'] for n in NAMES)
    return r

def audit(r):
    old = []
    for p in OLD_PATHS:
        for x in rows(p):
            old.append(dict(source_file=str(p.relative_to(ROOT)).replace('\\','/'),source_file_sha256=SHA(p.read_bytes()),id=x.get('id',x.get('source_card_id')),title=x['title'],content_brief=x.get('brief',x.get('content_brief')),row_sha256=SHA(CAN(x))))
    assert len(old) == 1100
    new = [dict(x,id=f'body-v10-card-{i:04d}') for i,x in enumerate(r,401)]
    allr = old + new
    vectors = [collections.Counter(s[i:i+2] for i in range(len(s)-1) if not any(c in '，。；、：？！《》“”' for c in s[i:i+2])) for x in allr for s in [x['title']+x['content_brief']]]
    df = collections.Counter(g for v in vectors for g in v)
    vs = [{g:n*(math.log((len(allr)+1)/(df[g]+1))+1) for g,n in v.items()} for v in vectors]
    norm = [math.sqrt(sum(v*v for v in x.values())) for x in vs]
    def sim(i,j): return sum(n*vs[j].get(g,0) for g,n in vs[i].items())/(norm[i]*norm[j])
    return [dict(sequence=401+i,card=x,nearest_cards=[dict(allr[j],score=round(v,6),pool='old1100' if j<1100 else 'current100') for v,j in sorted(((sim(1100+i,j),j) for j in range(len(allr)) if j!=1100+i),reverse=True)[:3]],index_old_count=1100,author_read_top2_full_briefs=False,metric_is_semantic_proof=False) for i,x in enumerate(new)]

def job_contract(job):
    from copy import deepcopy
    sys.path.insert(0,str(ROOT/'scripts'))
    from prepare_balanced_writing import validate_teacher_job_contract
    validate_teacher_job_contract(job)
    meta = job['metadata']; combo = job['system']+job['prompt']
    assert meta['output_format']=='plain_body' and '唯一JSON' not in combo
    if meta['writing_subtype']=='reading_reflection':
        assert job['system']==READING_SYSTEM and '现实叙述者' in job['system']
        assert '阅读感受' in job['prompt'] and '可从动作' not in combo and '写一份记叙作品' not in combo
    elif meta['genre']=='应用文':
        assert job['system']==APPLICATION_SYSTEM and '文书正稿' in combo
        assert '不重复题目' not in combo and '开头可按内容选动作' not in combo
        assert '虚构' in job['prompt'] and '署名' in job['prompt'] and '日期' in job['prompt']
    else:
        assert job['system']==CREATIVE_SYSTEM
        assert '合理虚构姓名' in combo and '人物用本情境给定的关系称呼，不额外起姓名' not in combo
    assert not any(m in combo for m in MARKERS)
    assert not any(n in combo for n in NAMES)

def freeze(r):
    a = rows(BASE/'401-500-neighbors.final-v3.actual100.jsonl')
    notes = rows(BASE/'401-500.author-full-neighbor-assessments.actual100.jsonl')
    assert len(a)==len(notes)==100
    out = BASE/'401-500-frozen-v2'
    cards, jobs, hashes = [], [], []
    for i,(x,n,near) in enumerate(zip(r,notes,a),401):
        assert n['sequence']==near['sequence']==i and n['author_read_actual_card_and_final_top2_full_briefs']
        grade, genre, subtype = int(x['grade']),x['genre'],x['writing_subtype']
        scope = '完整实用文书' if genre=='应用文' else '完整幻想小故事' if genre=='想象' else '低年级短写话（文字情景输入；不宣称图像理解）' if grade<=2 else '完整叙事/描写习作'
        c = dict(id=f'body-v10-card-{i:04d}',original_work_id=f'body-v10-plain-{i:04d}',grade=grade,grade_basis='synthetic reading/writing target; not protagonist age',genre=genre,writing_subtype=subtype,title=x['title'],content_brief=x['content_brief'],artifact_scope=scope,actual_teaching_target='阅读反思（叙事兼感受）' if subtype=='reading_reflection' else genre,author='Codex /root/essay_scale AI individually authored actual candidate situation; not human/expert certification',source_kind='synthetic',license='project-synthetic',scope_policy_sha256=POLICY_SHA,stage='concrete-card-candidate-not-prose',actual_generated_prose=False,independent_work_proven=False,independent_card_review_status='pending coordinator review',editorial_exclusions=['Do not echo editorial rules as body declarations','No heldout640 names or real minor identity details','No fabricated facts of real published works'],author_nearest_screening_note=n['reason'])
        lo,hi = POLICY['guidance'][str(grade)][genre]
        if subtype=='reading_reflection':
            system = READING_SYSTEM
            prompt = f'请为小学{grade}年级写一篇阅读感受，题目为《{x["title"]}》。本篇原创故事材料和读者起点：{x["content_brief"]}先让读者自然知道我正在读故事；用材料里的具体细节写我的理解变化，故事内发生的事情与现实读者的感受分清。篇幅参考{lo}至{hi}字，只算正文；自然分段，每段推进阅读发现或感受。只输出正文纯文本，不重复题目。'
            contract = 'original_story_reading_reflection_v1'
        elif genre=='应用文':
            system = APPLICATION_SYSTEM
            prompt = f'请直接写出以下虚构文书正稿，供小学{grade}年级阅读学习：{x["content_brief"]}直接面向指定受众成文，按事项自然结束，署名日期照题设使用。只输出正文纯文本，允许文书必要标题、称呼和落款。'
            contract = 'direct_application_document_v4'
        else:
            system = CREATIVE_SYSTEM
            prompt = f'请为小学{grade}年级写一篇{genre}作品，题目为《{x["title"]}》。具体情境：{x["content_brief"]}写作重点：{ANGLES[genre]}篇幅参考{lo}至{hi}字，只算正文；根据内容自然分段。只输出正文纯文本，不重复题目。'
            contract = 'positive_situation_creative_plain_v2'
        cap = 500 if grade<=2 or genre=='应用文' else 1100 if grade<=4 else 1500
        job = dict(id=c['original_work_id'],task='writing_body_draft',system=system,prompt=prompt,max_new_tokens=cap,temperature=0,metadata=dict(title=c['title'],grade=grade,grade_basis=c['grade_basis'],genre=genre,writing_subtype=subtype,actual_teaching_target=c['actual_teaching_target'],artifact_scope=scope,content_brief=c['content_brief'],original_work_id=c['original_work_id'],source_card_id=c['id'],source_card_sha256=SHA(CAN(c)),source_kind='synthetic',license='project-synthetic',scope_policy_sha256=POLICY_SHA,teacher_model='Qwen3.5-9B resident native nonthinking; execution controlled by coordinator',output_format='plain_body',generation_contract=contract,raw_paragraphs_preserved=True,go_export_single_paragraph=True,length_band=[lo,hi],length_is_guidance=True,stage='candidate',actual_generation_completed=False,teacher_generation_is_not_quality_pass=True,independent_work_proven=False,plan_version=10,final_student_query_requires_given_fields_or_explicit_fictional_example=genre=='应用文'))
        job_contract(job)
        cards.append(c);jobs.append(job);hashes.append(dict(job_id=job['id'],input_sha256=SHA(CAN({k:job[k] for k in ['system','prompt']})),job_sha256=SHA(CAN(job)),source_card_sha256=SHA(CAN(c))))
    # Whole-job regression controls catch previous system/user mode conflicts.
    from copy import deepcopy
    for subtype in ['reading_reflection','direct_document']:
        bad = deepcopy(next(j for j in jobs if j['metadata']['writing_subtype']==subtype))
        bad['system'] = CREATIVE_SYSTEM
        try: job_contract(bad)
        except AssertionError: pass
        else: raise AssertionError('mode/system conflict not rejected')
    bad = deepcopy(jobs[0]);bad['system']='严格输出唯一JSON对象。'
    try: job_contract(bad)
    except (AssertionError, ValueError): pass
    else: raise AssertionError('JSON/plain conflict not rejected')
    out.mkdir(exist_ok=False)
    outputs={}
    for name,data in [('cards.actual100.jsonl',cards),('jobs.body.jsonl',jobs),('job-input-hashes.actual100.jsonl',hashes),('nearest-audit.actual100.jsonl',[dict(x,author_read_top2_full_briefs=True,author_assessment=n['reason'],independent_card_review=False) for x,n in zip(a,notes)])]:outputs[name]=write(out/name,data)
    report = dict(frozen_at=datetime.datetime.now().astimezone().isoformat(),sequence_range=[401,500],actual_authored_cards=100,actual_jobs=100,planned_total_new_cards=200,grade_counts=dict(collections.Counter(str(c['grade']) for c in cards)),genre_counts=dict(collections.Counter(c['genre'] for c in cards)),subtype_counts=dict(collections.Counter(c['writing_subtype'] for c in cards)),scope_counts=dict(collections.Counter(c['artifact_scope'] for c in cards)),brief_character_range=[min(len(c['content_brief']) for c in cards),max(len(c['content_brief']) for c in cards)],output_cap_counts=dict(collections.Counter(str(j['max_new_tokens']) for j in jobs)),maximum_output_tokens_cap=sum(j['max_new_tokens'] for j in jobs),actual_generated_bodies=0,qualified_works_established=False,formal_ready_works=0,all_same_batch_and_old1100_nearest_screened_by_author=True,actual_independent_card_review=False,actual_prose_semantic_independence='pending actual teacher outputs, full text/plot grouping and review',reading_reflection_target_count=15,reading_reflection_actual_frame_pass='pending generated prose full review; source mode contract only',genre_scope_note='六类是课程主类，reading_reflection明确另存实际读后感目标；完整习作层级不是宣称读后感为纯叙事文。不得用题材卡替代实际文体验收。',new_contract_changes=['positive situation card; editorial exclusions separate metadata/system','generic fiction permits reasonable invented names with heldout scan','dedicated reading-reflection system/user prevents narrator becoming story character','dedicated direct practical document system/user'],whole_job_contract_positive_tests=100,whole_job_contract_negative_controls=3,six_marker_occurrences=0,heldout640_occurrences=0,source_files={str(p.relative_to(ROOT)).replace('\\','/'):SHA(p.read_bytes()) for p in OLD_PATHS+[SOURCE,POLICY_FILE,BASE/'401-500.author-full-neighbor-assessments.actual100.jsonl',BASE/'401-500.initial-to-revised.actual23.jsonl',BASE/'401-500.second-local-revision.actual1.jsonl',BASE/'401-500.third-local-revision.actual1.jsonl',BASE/'401-500-neighbors.initial.actual100.jsonl',BASE/'cards.401-500.authored.tsv',BASE/'401-500.metadata-only-local-revision.actual1.jsonl']},outputs=outputs,script_sha256=SHA(pathlib.Path(__file__).read_bytes()),gpu_calls=0,training_performed=False,training_ready=False,deployment=False)
    write(out/'manifest.json',report,False)
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':
    cards=load_cards()
    if sys.argv[1:] == ['--audit']:
        print(write(BASE/'401-500-neighbors.final-v3.actual100.jsonl',audit(cards)))
    elif sys.argv[1:] == ['--freeze']:
        freeze(cards)
    else:
        raise SystemExit('use --audit or --freeze; never invokes teacher')
