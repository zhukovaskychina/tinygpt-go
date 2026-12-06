"""Freeze concrete cards, CPU-only jobs, and unreviewed final student questions."""
import collections,csv,datetime,hashlib,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[3];BASE=pathlib.Path(__file__).parent
sys.path.insert(0,str(ROOT/'scripts'))
from prepare_balanced_writing import validate_teacher_job_contract
CAN=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
SHA=lambda x:hashlib.sha256(x.encode('utf8') if isinstance(x,str) else x).hexdigest()
ROWS=lambda p:list(map(json.loads,p.read_text(encoding='utf8').splitlines()))
SOURCE=BASE/'cards.501-600.revised-final-v1.tsv';FIRST=BASE/'401-500-frozen-v2'
POLICY_PATH=ROOT/'data/balanced-writing-v1/scope-v2/contract.json'
POLICY=json.loads(POLICY_PATH.read_text(encoding='utf8'));POLICY_SHA=SHA(POLICY_PATH.read_bytes())
assert POLICY_SHA=='9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd'
assert SHA((FIRST/'jobs.body.jsonl').read_bytes())=='94f8cf1e7c9af165c1b5202f7dfb93ed2ff63f365e4d64d36f7086241b0708e4'
assert SHA((FIRST/'cards.actual100.jsonl').read_bytes())=='cfbb26db170ea91ae1cf0c91df7a21c59e61392c34d564c504f370bfc3d8ee30'
FIRST_CARDS=ROWS(FIRST/'cards.actual100.jsonl');FIRST_JOBS=ROWS(FIRST/'jobs.body.jsonl')
CREATIVE_SYSTEM=next(j['system'] for j in FIRST_JOBS if j['metadata']['genre']=='写人')
APPLICATION_SYSTEM=next(j['system'] for j in FIRST_JOBS if j['metadata']['genre']=='应用文')
READING_SYSTEM='你是小学原创故事阅读感受范例编辑。现实叙述者是读故事的我，材料里的孩子、小兔等是故事内角色，正文自然说明我在读故事。按本题实际阅读关注，可推荐细节、比较行动或视角、联系生活、保留疑问、表达有据的不同意见、评价节奏或解释拟题，不规定每篇先误解再重读反转，也不规定以温暖道理结束。感受依据给定故事实际细节，已发生、计划与未知结果分清，现实读者不无说明地成为故事角色的朋友。生活联想可用适龄的虚构日常片段，不冒用真实作品名、作者、章节或名句。只输出正文纯文本，可自然分段，不重复题目，不输出JSON、提纲、问答或额外讲解。正文写阅读证据和想法，不把编辑要求改写成声明；语气自然，避免固定开场和重复总结。'
ANGLES={'记叙':'围绕这次经历中的实际行动与感受自然展开，不一律安排失败反转。','写人':'用人物自己的动作、话语和我的观察表现特点。','写景':'以具体景物与空间、时间层次为主，视线和站位清楚。','状物':'写具体表面、形状、使用观察或物品承载的记忆，细节前后对应。','想象':'明确是原创童话或幻想，围绕给定小目标展开，有实际完成或结束的收束。'}
READING_ANGLES={'recommend_detail':'向朋友推荐一个具体细节，说明它如何照应故事。','compare_viewpoints':'比较两位人物所处位置与各自感受。','connect_to_life':'把一个故事细节与适龄生活小事联系起来。','respectful_disagreement':'允许保留不同于人物的选择，说明理解与不同意见各自的依据。','remaining_questions':'区分已经读到的事实、自己的猜想和仍想知道的事。','compare_actions':'比较两个行动分别带来的认识。','comment_on_ending':'评论这个结尾带来的期待、着急或其他真实感受，保留文中未定的结果。','compare_narrative_pace':'比较赶路与停留两段的目光、声音和叙述节奏。','different_choices':'讨论两种选择如何并存，不强制把自己改成唯一赞同者。','recommend_character_detail':'推荐一个人物小动作，说明它为何打动读者。','compare_viewpoints_and_unknown':'并读两段视角，分清人物感受和故事没有交代的结果。','propose_story_title':'为读到的故事拟一个小题，用已有行动解释取题理由。'}
QUESTION_FOCUS={515:'向朋友推荐一个能照应开头的细节',516:'比较两个人对同一阵雨的不同心情',528:'谈谈这个故事使你联想到什么生活小事',529:'向同学推荐画面里一个值得留意的小动作',544:'谈谈你想修好风筝的愿望与人物保存经历的选择，可以保留不同意见',545:'谈谈猜结局的好奇，并分清故事已有的事实与仍不知道的事',547:'比较看地图和听外婆讲路带来的不同收获',563:'把两次问候联系起来，说说时间留下了什么',564:'谈谈这个停在等待中的结尾带来的感受',565:'把故事与自己熟悉住处的一种气味联系起来',567:'比较赶路和停留两段的节奏与感受',583:'谈谈喜欢新东西与珍惜旧物能否放在一起',584:'向同学推荐人物反复翻看那一页的小动作',585:'比较两段叙述里不同的心情，保留故事没交代的疑问',586:'给所读的故事拟个小题，再用两个已有动作说明取题理由'}
MARKERS=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
NAMES=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf8'))['forbidden_entities']

def contract(j):
    validate_teacher_job_contract(j)
    m=j['metadata'];both=j['system']+j['prompt']
    if m['writing_subtype']=='reading_reflection':
        assert j['system']==READING_SYSTEM and '本篇阅读写法' in j['prompt']
        assert '必须先误解再纠正' not in both and '可从动作' not in both
    elif m['genre']=='应用文':
        assert j['system']==APPLICATION_SYSTEM and '文书正稿' in both
        assert '开头可按内容选动作' not in both and '不重复题目' not in both
        assert '署名' in j['prompt'] and '日期' in j['prompt'] and '虚构' in j['prompt']
    else:assert j['system']==CREATIVE_SYSTEM and '合理虚构姓名' in both
    assert m['content_brief'] in j['prompt']
    assert not any(t in both for t in MARKERS) and not any(t in both for t in NAMES)

def main():
    rr=list(csv.DictReader(SOURCE.open(encoding='utf8'),delimiter='\t'))
    audit=ROWS(BASE/'501-600-neighbors.final.actual100.jsonl');notes=ROWS(BASE/'501-600.author-full-neighbor-assessments.actual100.jsonl')
    assert len(rr)==len(audit)==len(notes)==100
    assert collections.Counter(int(x['grade']) for x in rr)=={1:10,2:14,3:16,4:20,5:20,6:20}
    assert collections.Counter(x['genre'] for x in rr)=={'记叙':35,'写人':19,'写景':17,'状物':13,'想象':11,'应用文':5}
    assert sum(x['writing_subtype']=='reading_reflection' for x in rr)==15
    cards,jobs,hashes,queries=[],[],[],[]
    for seq,(x,a,n) in enumerate(zip(rr,audit,notes),501):
        assert seq==a['sequence']==n['sequence'] and n['author_read_actual_card_and_final_top2_full_briefs']
        assert x['title']==a['card']['title'] and x['content_brief']==a['card']['content_brief']
        grade=int(x['grade']);genre=x['genre'];subtype=x['writing_subtype'];reflection=subtype=='reading_reflection'
        template=next(c for c in FIRST_CARDS if c['grade']==grade and c['genre']==genre and (c['writing_subtype']=='reading_reflection')==reflection)
        c=dict(template,id=f'body-v10-card-{seq:04d}',original_work_id=f'body-v10-plain-{seq:04d}',title=x['title'],content_brief=x['content_brief'],writing_subtype=subtype,reflection_approach=x.get('reflection_approach',''),author_nearest_screening_note=n['reason'])
        assert 40<=len(c['content_brief'])<=90
        lo,hi=POLICY['guidance'][str(grade)][genre]
        if reflection:
            system=READING_SYSTEM
            prompt=f'请为小学{grade}年级写一篇阅读感受范例，题目为《{c["title"]}》。原创故事材料与本次关注：{c["content_brief"]}本篇阅读写法：{READING_ANGLES[c["reflection_approach"]]}篇幅参考{lo}至{hi}字，只算正文。自然写出阅读对象、证据和自己的想法。只输出正文纯文本，不重复题目。'
            mode='varied_original_story_reading_response_v2'
        elif genre=='应用文':
            system=APPLICATION_SYSTEM
            prompt=f'请直接写出以下虚构文书正稿，供小学{grade}年级阅读学习：{c["content_brief"]}直接面向给定受众成文，按事项自然结束，署名日期照题设使用。只输出正文纯文本，允许必要的文种标题、称呼和落款。'
            mode='direct_application_document_v4'
        else:
            system=CREATIVE_SYSTEM
            prompt=f'请为小学{grade}年级写一篇{genre}作品，题目为《{c["title"]}》。具体情境：{c["content_brief"]}写作重点：{ANGLES[genre]}篇幅参考{lo}至{hi}字，只算正文；按内容自然分段。只输出正文纯文本，不重复题目。'
            mode='positive_situation_creative_plain_v2'
        oldjob=next(j for j in FIRST_JOBS if j['metadata']['grade']==grade and j['metadata']['genre']==genre and (j['metadata']['writing_subtype']=='reading_reflection')==reflection)
        meta=dict(oldjob['metadata'],title=c['title'],content_brief=c['content_brief'],original_work_id=c['original_work_id'],source_card_id=c['id'],source_card_sha256=SHA(CAN(c)),writing_subtype=subtype,reflection_approach=c['reflection_approach'],generation_contract=mode,plan_version=10)
        job=dict(id=c['original_work_id'],task='writing_body_draft',system=system,prompt=prompt,max_new_tokens=500 if grade<=2 or genre=='应用文' else 1100 if grade<=4 else 1500,temperature=0,metadata=meta)
        contract(job)
        if reflection:
            prefix='我读一个原创故事：';assert c['content_brief'].startswith(prefix)
            story=c['content_brief'][len(prefix):].split('。',1)[0]+'。'
            question=f'请根据这个原创故事写一篇《{c["title"]}》的读后感范例，{QUESTION_FOCUS[seq]}。故事：{story}'
            evidence=[dict(quote=story,start=c['content_brief'].index(story),end=c['content_brief'].index(story)+len(story))]
        elif genre=='应用文':
            story=None;question=c['content_brief'];evidence=[dict(quote=question,start=0,end=len(question))]
        else:
            story=None;evidence=[]
            form='原创童话' if genre=='想象' else '虚构小短文' if grade<=2 else {'记叙':'虚构记叙文','写人':'虚构写人习作','写景':'写景习作范例','状物':'状物习作范例'}[genre]
            question=f'请写一篇《{c["title"]}》的{form}。'
        assert not any(t in question for t in MARKERS) and not any(t in question for t in NAMES)
        query=dict(parent_document_id=c['original_work_id'],source_card_id=c['id'],source_card_sha256=SHA(CAN(c)),title=c['title'],grade=grade,grade_basis=c['grade_basis'],genre=genre,writing_subtype=subtype,reflection_approach=c['reflection_approach'],artifact_scope=c['artifact_scope'],query_author='Codex /root/essay_scale AI source card and question author; not independent approver',final_question=question,final_question_sha256=SHA(question),question_is_teacher_generation_prompt=False,question_kind='story_material_and_reading_focus' if reflection else 'given_fictional_document_fields' if genre=='应用文' else 'open_title_and_form_request',original_story_material=story,card_literal_evidence=evidence,evidence_is_not_semantic_approval=True,actual_body_sha256=None,actual_body_binding_status='pending actual generated body join by parent; never fabricate body hash',query_review_pass=False,independent_query_review_required=True,query_body_pair_review_status='pending reviewer full reading of actual paired body',split='pending final course freeze',training_ready=False,deployment=False)
        cards.append(c);jobs.append(job);hashes.append(dict(job_id=job['id'],input_sha256=SHA(CAN({k:job[k] for k in ['system','prompt']})),job_sha256=SHA(CAN(job)),card_sha256=SHA(CAN(c))));queries.append(query)
    from copy import deepcopy
    for sub in ['reading_reflection','direct_document']:
        bad=deepcopy(next(j for j in jobs if j['metadata']['writing_subtype']==sub));bad['system']=CREATIVE_SYSTEM
        try:contract(bad)
        except (AssertionError,ValueError):pass
        else:raise AssertionError('mode conflict survived')
    bad=deepcopy(jobs[0]);bad['system']='严格输出唯一JSON对象。'
    try:contract(bad)
    except (AssertionError,ValueError):pass
    else:raise AssertionError('JSON/plain conflict survived')
    bad=deepcopy(next(j for j in jobs if j['metadata']['writing_subtype']=='reading_reflection'));bad['prompt']+='必须先误解再纠正。'
    try:contract(bad)
    except (AssertionError,ValueError):pass
    else:raise AssertionError('forced reversal survived')
    out=BASE/'501-600-frozen-v1';out.mkdir(exist_ok=False);files={}
    for name,data in [('cards.actual100.jsonl',cards),('jobs.body.jsonl',jobs),('job-input-hashes.actual100.jsonl',hashes),('student-questions.actual100.candidate.jsonl',queries),('nearest-audit.actual100.jsonl',[dict(a,author_read_top2_full_briefs=True,author_assessment=n['reason'],independent_review=False) for a,n in zip(audit,notes)])]:
        with (out/name).open('x',encoding='utf8',newline='\n') as f:f.write(''.join(CAN(v)+'\n' for v in data))
        files[name]=SHA((out/name).read_bytes())
    groups=collections.defaultdict(list)
    for q in queries:groups[q['final_question']].append(q['parent_document_id'])
    paths=[SOURCE,POLICY_PATH,FIRST/'cards.actual100.jsonl',FIRST/'jobs.body.jsonl',BASE/'cards.501-600.authored.tsv',BASE/'cards.501-600.style-revised.tsv',BASE/'501-600.reading-style-and-positive-card-revisions.actual18.jsonl',BASE/'501-600.neighbor-and-clarity-revisions.actual9.jsonl',BASE/'501-600-neighbors.initial.actual100.jsonl',BASE/'501-600-neighbors.final.actual100.jsonl',BASE/'501-600.author-full-neighbor-assessments.actual100.jsonl',ROOT/'scripts/prepare_balanced_writing.py']
    report=dict(frozen_at=datetime.datetime.now().astimezone().isoformat(),actual_authored_cards=100,actual_jobs=100,actual_unreviewed_student_questions=100,sequence_range=[501,600],planned_new200_card_count=200,grade_counts=dict(collections.Counter(str(c['grade']) for c in cards)),genre_counts=dict(collections.Counter(c['genre'] for c in cards)),scope_counts=dict(collections.Counter(c['artifact_scope'] for c in cards)),reading_reflection_targets=15,reading_approach_counts=dict(collections.Counter(c['reflection_approach'] for c in cards if c['writing_subtype']=='reading_reflection')),reading_frames_actual_prose_pass='pending actual outputs',output_cap_counts=dict(collections.Counter(str(j['max_new_tokens']) for j in jobs)),maximum_output_tokens_cap=sum(j['max_new_tokens'] for j in jobs),brief_character_range=[min(len(c['content_brief']) for c in cards),max(len(c['content_brief']) for c in cards)],old_card_count_indexed=1200,current_other_cards_per_query=99,actual_author_initial_top2_full_briefs_read=200,changed_final_neighbors_full_read=True,author_screening_not_independent_review=True,whole_job_positive_checks=100,whole_job_negative_controls=4,six_marker_occurrences=0,heldout640_name_occurrences=0,final_question_duplicate_groups=[dict(question=k,parents=v) for k,v in groups.items() if len(v)>1],query_review_pass=False,body_hashes='unknown until actual generated body join',actual_generated_bodies=0,qualified_works_established=False,formal_ready_works=0,gpu_calls=0,training_performed=False,training_ready=False,deployment=False,input_files={str(p.relative_to(ROOT)).replace('\\','/'):SHA(p.read_bytes()) for p in paths},outputs=files,script_sha256=SHA(pathlib.Path(__file__).read_bytes()),next='Coordinator card/job check, actual prose generation; join exact body and natural question for same independent full review, later plot grouping, split, encoding/exposure and observed student stop')
    with (out/'manifest.json').open('x',encoding='utf8') as f:f.write(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ['actual_authored_cards','grade_counts','genre_counts','reading_approach_counts','output_cap_counts','maximum_output_tokens_cap','brief_character_range','outputs']},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
