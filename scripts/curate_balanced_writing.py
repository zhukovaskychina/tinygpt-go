#!/usr/bin/env python3
"""Parse, review, cluster and stage a writing corpus. No automatic semantic pass."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import zlib

from prepare_balanced_writing import (GENRES, BANDS, ROOT, SYSTEM, dumps, sha,
                                      file_sha, job_sha, input_sha, write_jsonl, REVIEW_SYSTEM, EXTRACT_SYSTEM)
from prompt_contract import TASK_LABELS, assert_no_task_markers

RUBRIC = ('topic_alignment','age_appropriate','perspective_consistent','causal_coherence',
          'numbers_consistent','complete_ending','no_repetition','language_correct',
          'facts_constraints','outline_grounded','material_grounded','qa_supported',
          'privacy_safe','genre_appropriate')
DRAFT_RUBRIC=tuple(k for k in RUBRIC if k not in ('outline_grounded','material_grounded','qa_supported'))

def load_rows(path):
    with Path(path).open(encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]

def single_paragraph(text):
    """Whitespace-only format normalization; retain untouched teacher body separately."""
    return re.sub(r'\s+', '', text).strip()

def quality_flags(body,grade):
    flags=[]
    if grade not in BANDS:return ['unknown_grade']
    lo,hi=BANDS[grade]
    if not lo<=len(body)<=hi:flags.append('grade_length')
    if not re.search(r'''[。！？!?][”’」』"']*$|\d+年\d+月\d+日$''',body):flags.append('incomplete_ending')
    if re.search(r'(?:^问：|^答：|【(?:作文|写作|对话)】|作为[一名]*AI|字数[：:]|未完待续|待续|……$)',body):flags.append('format_or_meta')
    sentences=[x for x in re.split(r'[。！？!?]',body) if len(x)>=7]
    if len(sentences)!=len(set(sentences)):flags.append('repeated_sentence')
    if re.search(r'(.{5,25})\1\1',body):flags.append('repeated_span')
    if re.search(r'(?:1[3-9]\d{9}|\d{6,}@|[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,})',body):flags.append('possible_private_identifier')
    if any(label in body for label in TASK_LABELS):flags.append('task_marker_anywhere')
    return flags

def parse_output(job,output,forbidden):
    flags=[]
    if output.get('job_id')!=job['id']:flags.append('job_id_mismatch')
    if output.get('input_sha256')!=input_sha(job):flags.append('input_sha_mismatch')
    if output.get('job_sha256')!=job_sha(job):flags.append('job_sha_mismatch')
    if output.get('finish_reason') not in ('stop','eos','eos_token'):flags.append('truncated_output')
    try:
        value=json.loads(output.get('raw_text',''))
        if not isinstance(value,dict):raise ValueError('object required')
    except (ValueError,TypeError):return None,flags+['invalid_json']
    required={'title','body','grade','genre','outline','material_brief','qa','edits','reject_reason'}
    if not required<=value.keys():return None,flags+['missing_fields']
    if not all(isinstance(value[k],str) for k in ('title','body','genre','material_brief','reject_reason')):
        return None,flags+['invalid_string_types']
    if value['reject_reason']:
        return None,flags+['teacher_rejected:'+value['reject_reason']]
    grade=value['grade']; genre=value['genre']
    if type(grade) is not int or grade not in BANDS:return None,flags+['unknown_grade']
    if genre not in GENRES:flags.append('unknown_genre')
    if job['task']=='writing_generate' and (grade!=job['metadata']['grade'] or genre!=job['metadata']['genre']):
        flags.append('assignment_changed')
    body=single_paragraph(value['body']); flags+=quality_flags(body,grade)
    if not value['title'] or len(value['title'])>40:flags.append('invalid_title')
    outline=value['outline']; qa=value['qa']
    if not isinstance(outline,list) or not 3<=len(outline)<=5 or not all(isinstance(x,str) and x.strip() for x in outline):flags.append('invalid_outline')
    if not 40<=len(single_paragraph(value['material_brief']))<=90:flags.append('invalid_material')
    if not isinstance(value['edits'],list):flags.append('invalid_edits')
    elif not all(isinstance(e,dict) and all(isinstance(e.get(k),str) for k in ('before','after','reason')) for e in value['edits']):flags.append('invalid_edits')
    elif job['task']=='writing_edit':
        original=job['prompt'].split('\n原文：',1)[-1].rsplit('\n输出字段：',1)[0]
        if single_paragraph(original)!=body and not value['edits']:flags.append('unreported_edit')
        for edit in value['edits']:
            if edit['before'] and edit['before'] not in original:flags.append('edit_before_not_in_source')
            if edit['after'] and single_paragraph(edit['after']) not in body:flags.append('edit_after_not_in_body')
            if not edit['reason'].strip():flags.append('edit_without_reason')
    if not isinstance(qa,list) or len(qa)!=3:flags.append('invalid_qa')
    else:
        questions=[]
        for item in qa:
            if not isinstance(item,dict) or not all(isinstance(item.get(k),str) and item[k].strip() for k in ('question','answer','quote')):
                flags.append('invalid_qa'); continue
            quote=single_paragraph(item['quote'])
            if len(quote)<5 or body.count(quote)!=1:flags.append('unsupported_quote')
            questions.append(single_paragraph(item['question']))
        if len(set(questions))!=3:flags.append('duplicate_question')
        valid_quotes=[single_paragraph(item['quote']) for item in qa if isinstance(item,dict) and isinstance(item.get('quote'),str)]
        if len(valid_quotes)!=len(set(valid_quotes)):flags.append('duplicate_support_quote')
    # Check all generated text, not only body; identities cannot hide in QA or outlines.
    full=dumps(value)
    if any(name in full for name in forbidden):flags.append('heldout_name_leak')
    # All fields that become either user or assistant content must be tag-free.
    rendered_parts=[body,single_paragraph(value['title']),single_paragraph(value['material_brief'])]
    if isinstance(outline,list):rendered_parts.extend(single_paragraph(x) for x in outline if isinstance(x,str))
    if isinstance(qa,list):
        rendered_parts.extend(single_paragraph(item.get(k,'')) for item in qa if isinstance(item,dict)
                              for k in ('question','answer') if isinstance(item.get(k,''),str))
    if any(label in text for text in rendered_parts for label in TASK_LABELS):flags.append('task_marker_anywhere')
    doc=dict(document_id=job['id'],title=single_paragraph(value['title']),body=body,
             body_raw=value['body'],body_sha256=sha(body),grade=grade,genre=genre,
             outline=outline,material_brief=single_paragraph(value['material_brief']),qa=qa,edits=value['edits'],
             source_kind=job['metadata']['source_kind'],source_metadata=job['metadata'],
             teacher_job_sha256=job_sha(job),teacher_output_sha256=sha(dumps(output)),
             quality_flags=sorted(set(flags)),stage='candidate',semantic_review_pass=False)
    return doc,sorted(set(flags))

def _fingerprints(body):
    # Content sampling is stable under prefix insertion (position strides are not).
    if len(body)<12:return {body}
    windows={body[i:i+12] for i in range(len(body)-11)}
    picked={w for w in windows if zlib.crc32(w.encode('utf-8'))%13==0}
    return picked or windows

def group_documents(docs, external=()):
    """Near duplicate connected components, with external eval references locked out.

    Lexical grouping is conservative, not a semantic originality certification.
    Reused plot/theme structure must additionally be judged in semantic review.
    """
    all_docs=list(docs)+[dict(d,external_reference=True) for d in external]
    parents=list(range(len(all_docs))); buckets=defaultdict(list); exact={}; lineage={}; comparisons=0
    def find(i):
        while parents[i]!=i:parents[i]=parents[parents[i]];i=parents[i]
        return i
    def union(i,j):
        a,b=find(i),find(j)
        if a!=b:parents[max(a,b)]=min(a,b)
    for i,doc in enumerate(all_docs):
        original=doc.get('original_work_id',doc.get('source_metadata',{}).get('original_work_id',doc['document_id']))
        if original in lineage:union(i,lineage[original])
        else:lineage[original]=i
        body=single_paragraph(doc['body']); key=sha(body)
        if key in exact:union(i,exact[key])
        else:exact[key]=i
        candidates=set()
        for fp in _fingerprints(body):candidates.update(buckets[fp])
        for j in candidates:
            other=single_paragraph(all_docs[j]['body'])
            if min(len(body),len(other))/max(len(body),len(other),1)<.8:continue
            comparisons+=1
            if SequenceMatcher(None,body,other,autojunk=False).ratio()>=.85:union(i,j)
        for fp in _fingerprints(body):buckets[fp].append(i)
    groups=defaultdict(list)
    for i in range(len(all_docs)):groups[find(i)].append(i)
    for members in groups.values():
        group='writing-'+sha('|'.join(sorted(all_docs[i]['document_id'] for i in members)))[:20]
        overlaps=any(all_docs[i].get('external_reference') for i in members)
        bucket=int(sha(group)[:8],16)%100
        split='train' if bucket<90 else ('opened-dev' if bucket<95 else 'construction-isolated')
        for i in members:
            if i>=len(docs):continue
            docs[i].update(similarity_group=group,split='quarantine-eval-overlap' if overlaps else split,
                           similarity_group_size=len(members),external_overlap=overlaps)
    return dict(groups=len(groups),near_duplicate_comparisons=comparisons,
                multi_document_groups=sum(len(v)>1 for v in groups.values()),external_references=len(external))

def review_job(doc):
    checks='、'.join(RUBRIC)
    prompt=('你在复审另一轮生成或编辑的候选作品。不要因格式/长度合格而通过；逐项检查全文及所有提纲、素材、问答。'
            '特别查题文一致、人物和我/他视角、事件因果、应用文数字、结尾真正完成、重复套话、事实错误、引用是否唯一且足以支持答案。'
            '想象文区分虚构设定与科学事实。旧学生文章不可因已编辑就信任。'
            '若正文与任务要求不符应拒绝。输出唯一JSON：{accept:布尔,rubric:{每个指定键:布尔},'
            'issues:[具体原文与原因],qa_checks:[{index:0到2,supported:布尔,reason:具体说明}],'
            'fact_checks:[{claim:文内需核对的事实或数字,result:正确/不确定/不适用,reason:说明}],'
            'originality_note:说明具体情节和套话风险}。指定rubric键：'+checks+'。\n候选：'+
            dumps({k:doc[k] for k in ('document_id','title','grade','genre','body_raw','outline','material_brief','qa','edits','source_kind','source_metadata')}))
    return dict(id='review-'+doc['document_id'],task='writing_review',system=REVIEW_SYSTEM,prompt=prompt,max_new_tokens=1800,temperature=.1,
                metadata=dict(document_id=doc['document_id'],body_sha256=doc['body_sha256'],stage='candidate',
                              review_limitation='same teacher model second pass, not expert or independent review'))

def diversity_jobs(docs):
    """Compare scene siblings, so grade/style paraphrases cannot inflate work counts."""
    groups=defaultdict(list);v2=[]
    for doc in docs:
        if doc['quality_flags'] or doc.get('external_overlap'):continue
        meta=doc['source_metadata']
        if meta.get('plan_version',1)>=2:
            v2.append(doc);continue
        key=('synthetic',meta.get('scene'),meta.get('development')) if doc['source_kind']=='synthetic' else ('legacy-title',doc['title'])
        groups[key].append(doc)
    if v2:
        # Compare the ACTUAL prose, across cells, instead of forcing each scene
        # or outline family into one work. Neighbors are candidates, not unions.
        import math
        posting=defaultdict(list);vectors=[]
        for i,doc in enumerate(v2):
            text=doc['body'];tokens={text[n:n+2] for n in range(len(text)-1)};vectors.append(tokens)
            for token in tokens:posting[token].append(i)
        for start in range(0,len(v2),10):
            primary=set(range(start,min(start+10,len(v2))));members=set(primary)
            for i in primary:
                scores=defaultdict(float)
                for token in vectors[i]:
                    matches=posting[token]
                    if len(matches)>max(30,len(v2)//6):continue
                    weight=math.log((len(v2)+1)/(len(matches)+1))**2
                    for j in matches:
                        if i!=j:scores[j]+=weight
                nearest=sorted(scores,key=lambda j:(-scores[j],v2[j]['document_id']))
                members.update(nearest[:2])
                cross=[j for j in nearest if (v2[j]['grade'],v2[j]['genre'])!=(v2[i]['grade'],v2[i]['genre'])]
                members.update(cross[:1])
            groups[('actual-text-v2',str(start))]=[v2[i] for i in sorted(members)]
    jobs=[]
    for key,values in sorted(groups.items()):
        # Typical synthetic sibling groups have 36 works; fail instead of silent truncation.
        if len(values)>80:raise ValueError('diversity group too large; explicitly redesign comparison graph: '+str(key))
        brief=[dict(document_id=d['document_id'],grade=d['grade'],genre=d['genre'],title=d['title'],body=d['body']) for d in values]
        prompt=('比较同一素材区域的候选全文。目标是统计独立作品，不是统计换措辞的行数。'
                '相同背景不等于重复；但把同一事件换人称、年级词句、细节名称或体裁包装仍是一篇作品的变体。'
                '检查人物关系、关键行动顺序、问题与解决办法、独特观察和结尾。应用文若有实际不同用途与事实可独立。'
                '输出唯一JSON：{distinct_ids:[独立作品ID],duplicate_groups:[{ids:[两个或更多近义改写ID],reason:具体相同事件}],'
                'reject_ids:[{id:质量不合格或无法判断ID,reason:具体理由}],notes:整体多样性说明}。'
                '每个输入ID必须恰好出现在一种分类中，不得遗漏，不要将每篇都机械判独立。全文：'+dumps(brief))
        jobs.append(dict(id='diversity-'+sha(dumps(key))[:20],task='writing_diversity',system=REVIEW_SYSTEM,prompt=prompt,
                         max_new_tokens=2200,temperature=.1,metadata=dict(stage='candidate',comparison_key=list(key),
                         document_sha256={d['document_id']:d['body_sha256'] for d in values},
                         limitation='same teacher model sibling comparison; independent stratified review still required')))
    return jobs

def apply_diversity(docs,jobs,outputs):
    index={j['id']:j for j in jobs}; docs_by_id={d['document_id']:d for d in docs}; seen=set()
    if len(index)!=len(jobs):raise ValueError('duplicate diversity job id')
    for doc in docs:doc['diversity_review_pass']=False
    for output in outputs:
        oid=output.get('job_id')
        if oid in seen:raise ValueError('duplicate diversity output')
        seen.add(oid);job=index.get(oid)
        if not job:raise ValueError('unknown diversity output')
        if output.get('input_sha256')!=input_sha(job) or output.get('job_sha256')!=job_sha(job) or output.get('finish_reason') not in ('stop','eos','eos_token'):continue
        expected=job['metadata']['document_sha256']
        if any(did not in docs_by_id or docs_by_id[did]['body_sha256']!=h for did,h in expected.items()):continue
        try:
            value=json.loads(output['raw_text'])
            distinct=value['distinct_ids']; duplicates=value['duplicate_groups']; reject=value['reject_ids']
            if not isinstance(distinct,list) or not all(isinstance(x,str) for x in distinct):continue
            if not isinstance(duplicates,list) or not isinstance(reject,list) or not value.get('notes'):continue
            if not all(isinstance(g,dict) and isinstance(g.get('ids'),list) and len(g['ids'])>=2 and g.get('reason') for g in duplicates):continue
            if not all(isinstance(r,dict) and isinstance(r.get('id'),str) and r.get('reason') for r in reject):continue
            accounted=distinct+[did for g in duplicates for did in g['ids']]+[r['id'] for r in reject]
            if len(set(accounted))!=len(accounted) or set(accounted)!=set(expected):continue
        except (ValueError,TypeError,KeyError):continue
        for did in distinct:docs_by_id[did]['diversity_review_pass']=True
        for r in reject:
            docs_by_id[r['id']]['quality_flags'].append('diversity_review_rejected:'+r['reason'])
        for group in duplicates:
            # Merge complete lexical components, retaining split isolation transitively.
            old_groups={docs_by_id[did]['similarity_group'] for did in group['ids']}
            members=[d for d in docs if d['similarity_group'] in old_groups]
            gid='semantic-'+sha('|'.join(sorted(d['document_id'] for d in members)))[:20]
            bucket=int(sha(gid)[:8],16)%100
            split='train' if bucket<90 else ('opened-dev' if bucket<95 else 'construction-isolated')
            overlap=any(d.get('external_overlap') for d in members)
            for doc in members:
                doc.update(similarity_group=gid,similarity_group_size=len(members),
                           split='quarantine-eval-overlap' if overlap else split,
                           semantic_duplicate_reason=group['reason'])
            # All group members were classified but count as one independent work.
            for did in group['ids']:docs_by_id[did]['diversity_review_pass']=True
    return dict(jobs=len(jobs),outputs=len(outputs),documents_classified=sum(d['diversity_review_pass'] for d in docs))

def accept_review(doc,review):
    if doc.get('quality_flags') or not isinstance(review,dict) or review.get('accept') is not True:return False
    rubric=review.get('rubric',{})
    if not isinstance(rubric,dict) or not all(rubric.get(k) is True for k in RUBRIC):return False
    qa=review.get('qa_checks',[])
    if not isinstance(qa,list) or len(qa)!=3:return False
    if {x.get('index') for x in qa if isinstance(x,dict)}!={0,1,2}:return False
    if not all(x.get('supported') is True and isinstance(x.get('reason'),str) and x['reason'].strip() for x in qa):return False
    facts=review.get('fact_checks')
    if not isinstance(facts,list) or not facts:return False
    if not all(isinstance(x,dict) and x.get('result') in ('正确','不适用') and x.get('reason') for x in facts):return False
    if not isinstance(review.get('issues'),list) or review['issues']:return False
    return isinstance(review.get('originality_note'),str) and bool(review['originality_note'].strip())

def audit_selection(docs):
    """Two per grade/genre plus every risky source/group; independent reader required."""
    selected={}; cells=defaultdict(list)
    for doc in docs:
        if doc.get('split')!='train' or not doc.get('semantic_review_pass') or not doc.get('diversity_review_pass'):continue
        cells[(doc['grade'],doc['genre'])].append(doc)
        if (doc.get('source_kind')!='synthetic' or doc.get('edits') or doc.get('similarity_group_size',1)>1
                or doc.get('editorial_changes_sha256') or doc.get('editor_format_resolution') or doc.get('grade') not in range(1,7)):
            selected[doc['document_id']]=('high-risk-source-edit-or-near-duplicate',doc)
    for values in cells.values():
        for doc in sorted(values,key=lambda d:sha(d['document_id']))[:2]:
            selected.setdefault(doc['document_id'],('stratified-two-per-cell',doc))
    return [dict(document_id=key,reason=reason,body_sha256=d['body_sha256'],grade=d['grade'],genre=d['genre'],
                 title=d['title'],body_raw=d['body_raw'],outline=d.get('outline',[]),material_brief=d.get('material_brief',''),qa=d.get('qa',[]),
                 review_required=dict(reviewer='',independent_of_teacher=True,accept=None,rubric={},issues=[],notes=''))
            for key,(reason,d) in sorted(selected.items())]

def readiness(docs,independent=(),scope_policy=None):
    if scope_policy is not None:return scoped_readiness(docs,independent,scope_policy)
    good=[d for d in docs if d.get('split')=='train' and d.get('semantic_review_pass') and d.get('diversity_review_pass') and not d.get('quality_flags')]
    # A near-duplicate component contributes at most one independent work.
    groups={}
    for d in good:groups.setdefault(d['similarity_group'],d)
    counts=Counter(f"{d['grade']}/{d['genre']}" for d in groups.values())
    missing=[f'{g}/{genre}' for g in range(1,7) for genre in GENRES if counts[f'{g}/{genre}']<120]
    expected={x['document_id']:x for x in audit_selection(docs)}
    passed={}
    for r in independent:
        did=r.get('document_id'); selected=expected.get(did)
        if not selected:continue
        if r.get('body_sha256')!=selected['body_sha256']:continue
        if r.get('independent_of_teacher') is not True or not r.get('reviewer') or r.get('accept') is not True:continue
        if not all(r.get('rubric',{}).get(k) is True for k in RUBRIC) or r.get('issues')!=[]:continue
        passed[did]=r
    missing_audits=sorted(set(expected)-passed.keys())
    leakage_complete=bool(docs) and all(d.get('external_leakage_audit_complete') for d in docs)
    ready=len(groups)>=6000 and not missing and len(expected)>=72 and not missing_audits and leakage_complete
    return dict(stage='candidate',training_ready=ready,independent_train_works=len(groups),qualified_train_documents=len(good),
                cells=dict(counts),cells_below_120=missing,independent_audit_required=len(expected),
                independent_audit_passed=len(passed),independent_audit_missing=missing_audits,
                external_leakage_audit_complete=leakage_complete,
                limitations=['lexical similarity is not semantic originality proof','same teacher review is not expert certification',
                             'Go output is single paragraph; raw teacher paragraphs retained',
                             'writing gate only; comprehensive recipe, exposure, vocab, context and six abilities are separate gates'])

def load_scope_policy(path):
    value=json.loads(Path(path).read_text(encoding='utf-8'))
    if value.get('proposal_only') is not False:raise ValueError('scope policy must be formally selected, not a proposal')
    if value.get('independent_train_works_minimum',0)<6000 or value.get('complete_higher_grade_compositions_minimum',0)<3000:
        raise ValueError('scope policy cannot lower authorized6000/3000 floor')
    return value,file_sha(path)

def _scope_qualified(doc,policy,policy_sha):
    assessment=doc.get('scope_review',{})
    if not isinstance(assessment,dict):return False
    if not isinstance(doc.get('body'),str) or sha(doc['body'])!=doc.get('body_sha256'):return False
    if assessment.get('policy_sha256')!=policy_sha or assessment.get('body_sha256')!=doc.get('body_sha256'):return False
    if not assessment.get('reviewer') or assessment.get('independent_of_teacher') is not True or assessment.get('complete_for_scope') is not True:return False
    if assessment.get('age_appropriate') is not True or not assessment.get('original_work_id'):return False
    if doc.get('artifact_scope') not in policy['artifact_scopes']:return False
    if not (doc.get('semantic_review_pass') or doc.get('body_review_pass')) or not doc.get('diversity_review_pass'):return False
    if doc.get('external_overlap') or not doc.get('external_leakage_audit_complete'):return False
    # Original length/layout flags remain in historical records; a fresh bound
    # scope review may accept their real complete purpose. Content flags stay hard.
    if any(flag not in ('grade_length','paragraph_count') for flag in doc.get('quality_flags',[])):return False
    basis=assessment.get('grade_basis')
    if basis=='verified-source' and not doc.get('grade_verified_from_source'):return False
    if basis=='synthetic-target' and doc.get('source_kind')!='synthetic':return False
    if basis=='source-unknown' and doc.get('grade') not in (None,'unknown'):return False
    if basis not in ('verified-source','synthetic-target','source-unknown'):return False
    if 'full' in doc.get('teaching_operations',['full']) and not str(assessment.get('final_user_prompt','')).strip():return False
    return True

def scoped_readiness(docs,independent,scope_policy):
    policy,policy_sha=load_scope_policy(scope_policy)
    qualified=[d for d in docs if d.get('split')=='train' and _scope_qualified(d,policy,policy_sha)]
    # One representative per both originality cluster and parent work lineage.
    representatives=[];seen_groups=set();seen_parents=set()
    for doc in sorted(qualified,key=lambda d:d['document_id']):
        group=doc['similarity_group'];parent=doc['scope_review']['original_work_id']
        if group in seen_groups or parent in seen_parents:continue
        representatives.append(doc);seen_groups.add(group);seen_parents.add(parent)
    fragments=[d for d in representatives if '片段' in d['artifact_scope']]
    works=[d for d in representatives if '片段' not in d['artifact_scope']]
    higher=[d for d in works if d.get('grade') in (4,5,6) and d['artifact_scope'] in ('完整叙事/描写习作','完整幻想小故事')]
    counts=Counter(f"{d.get('grade','unknown')}/{d['genre']}" for d in works)
    audits= audit_selection([dict(d,semantic_review_pass=True,diversity_review_pass=True) for d in works])
    expected={r['document_id']:r for r in audits};passed={}
    for review in independent:
        expected_doc=expected.get(review.get('document_id'))
        if not expected_doc or review.get('body_sha256')!=expected_doc['body_sha256']:continue
        if review.get('independent_of_teacher') is not True or not review.get('reviewer') or review.get('accept') is not True:continue
        if not all(review.get('rubric',{}).get(k) is True for k in DRAFT_RUBRIC) or review.get('issues')!=[]:continue
        passed[review['document_id']]=review
    missing=sorted(expected.keys()-passed.keys())
    scope_counts=Counter(d['artifact_scope'] for d in representatives)
    scope_chars=Counter()
    for doc in representatives:scope_chars[doc['artifact_scope']]+=len(doc['body'])
    deficits={}
    for grade,genres in policy.get('proposed6000_distribution',{}).items():
        for genre,target in genres.items():deficits[f'{grade}/{genre}']=max(0,target-counts[f'{grade}/{genre}'])
    source_counts=Counter(str(d.get('source_grade','synthetic-target:'+str(d.get('grade')))) for d in works)
    minimum=policy['independent_train_works_minimum'];higher_minimum=policy['complete_higher_grade_compositions_minimum']
    ready=len(works)>=minimum and len(higher)>=higher_minimum and len(expected)>=72 and not missing
    return dict(stage='writing-data-scope-gate',gate_scope='writing data only, not whole-course training approval or student capability',
                training_ready=ready,writing_data_ready=ready,scope_policy_path=str(scope_policy),scope_policy_sha256=policy_sha,
                independent_train_works=len(works),complete_higher_grade_compositions=len(higher),
                independent_work_minimum=minimum,complete_higher_grade_minimum=higher_minimum,
                qualified_fragment_sources_not_counted_as_works=len(fragments),artifact_scope_counts=dict(scope_counts),
                artifact_scope_original_characters=dict(scope_chars),actual_grade_genre_counts=dict(counts),
                verified_source_grade_counts=dict(source_counts),distribution_planning_deficits=deficits,
                distribution_targets_are_not_hidden_equal_cell_gates=True,independent_audit_required=len(expected),
                independent_audit_passed=len(passed),independent_audit_missing=missing,
                actual_student_go_eos_or_newline_stop='not evaluated by this data gate; report independently',
                student_capability_verified=False,
                limitations=['length guidance is not a content-quality oracle','fragments/outlines/material/QA and revisions do not increase works',
                             'teacher EOS is not observed student Go stop evidence','whole-course recipe/exposure/vocab/retention remain separate gates'])

def derivative_rows(doc,scope_policy=None):
    if scope_policy is not None:return scoped_teaching_rows(doc,scope_policy)
    base=dict(subject='writing',capability='essay',document_id=doc['document_id'],source_kind=doc['source_kind'],
              group=doc['similarity_group'],split=doc['split'],grade=doc['grade'],genre=doc['genre'],
              original_body_sha256=doc['body_sha256'],license=doc['source_metadata'].get('license','project-synthetic'))
    body=doc['body']; title=doc['title']; low,high=BANDS[doc['grade']]
    tasks=[('full',f'请为{doc["grade"]}年级写一篇{doc["genre"]}短文，题目是《{title}》，约{low}至{high}字。',body),
           ('expand','请把这些素材扩写成一篇完整短文，保留人物关系和事情的结果：'+doc['material_brief'],body),
           ('outline','请给下面这篇短文列出简明提纲：'+body,'；'.join(doc['outline'])+'。')]
    # Deliberately introduced duplicate, explicitly labelled, not an alleged student error.
    first=re.search(r'.+?[。！？!?]',body)
    if not first:raise ValueError('no sentence for revision '+doc['document_id'])
    duplicate=first.group(); draft=body[:first.end()]+duplicate+body[first.end():]
    tasks.append(('deduplicate','这是专门编写的修改练习。下面短文有一句被连续重复了一次，请只删除多余的那一句，保留其他内容：'+draft,body))
    rows=[]
    for task,prompt,answer in tasks:
        rows.append(dict(base,id=doc['document_id']+'-'+task,task='writing-'+task,stage='candidate',
                         messages=[dict(role='user',content=single_paragraph(prompt)),dict(role='assistant',content=single_paragraph(answer))]))
    reading=[]
    for i,qa in enumerate(doc['qa']):
        reading.append(dict(base,id=doc['document_id']+f'-read-{i}',subject='reading',capability='chat',task='reading-grounded',stage='candidate',
                            support_quote=qa['quote'],messages=[dict(role='user',content=single_paragraph('请根据短文回答问题。短文：'+body+'问题：'+qa['question'])),
                                                            dict(role='assistant',content=single_paragraph(qa['answer']))]))
    for row in rows+reading:assert_no_task_markers(row['messages'])
    return rows,reading

def derivative_review_bound(doc,field):
    flag='material_review_pass' if field=='material_brief' else field+'_review_pass'
    digest_field='material_review_sha256' if field=='material_brief' else field+'_review_sha256'
    value=doc.get(field)
    actual=sha(value) if isinstance(value,str) else sha(dumps(value))
    return doc.get(flag) is True and doc.get(digest_field)==actual


def scoped_teaching_rows(doc,scope_policy):
    policy,policy_sha=load_scope_policy(scope_policy)
    if not _scope_qualified(doc,policy,policy_sha):raise ValueError('source work lacks bound scope/quality/independence review')
    selected=doc.get('teaching_operations',['full']);writing=[];reading=[]
    allowed={'full','read_facts','outline','expand','remove_duplicate'}
    if not set(selected)<=allowed:raise ValueError('unknown teaching operation')
    assessment=doc['scope_review'];body=doc['body']
    base=dict(document_id=doc['document_id'],original_work_id=assessment['original_work_id'],group=doc['similarity_group'],
              split=doc['split'],source_kind=doc['source_kind'],grade=doc.get('grade'),genre=doc['genre'],
              artifact_scope=doc['artifact_scope'],body_sha256=doc['body_sha256'],scope_policy_sha256=policy_sha,
              stage='reviewed-candidate',quality_status='independently-reviewed-at-explicit-teaching-scope')
    def add(kind,prompt,answer):
        messages=[dict(role='user',content=single_paragraph(prompt)),dict(role='assistant',content=single_paragraph(answer))]
        assert_no_task_markers(messages)
        writing.append(dict(base,id=doc['document_id']+'-'+kind,subject='writing',capability='essay',task=kind,messages=messages))
    if 'full' in selected:
        prompt=assessment.get('final_user_prompt')
        if not isinstance(prompt,str) or not prompt.strip():raise ValueError('final natural writing request must be explicitly reviewed')
        add('write-'+('practical-document' if doc['genre']=='应用文' else 'source-work'),prompt,body)
    if 'outline' in selected:
        if not derivative_review_bound(doc,'outline') or not doc.get('outline'):raise ValueError('outline operation not reviewed or changed after review')
        add('outline-source','请根据下面的短文列出简明提纲：'+body,'；'.join(doc['outline'])+'。')
    if 'expand' in selected:
        brief=doc.get('material_brief','')
        if not derivative_review_bound(doc,'material_brief') or not brief or len(single_paragraph(brief))>=len(body):
            raise ValueError('expansion needs reviewed shorter real material; never pad a brief longer than the work')
        add('expand-given-material','请把这些具体素材扩写成完整短文，保留人物关系与事情结果：'+brief,body)
    if 'remove_duplicate' in selected:
        match=re.search(r'.+?[。！？!?]',body)
        if not match:raise ValueError('no source sentence for duplicate-removal exercise')
        draft=body[:match.end()]+match.group()+body[match.end():]
        add('remove-known-duplicate','这是专门编写的修改练习。请只删除下面连续重复的一句，保留其他内容：'+draft,body)
    if 'read_facts' in selected:
        if not derivative_review_bound(doc,'qa'):raise ValueError('reading facts need their own semantic review bound to actual QA')
        qa=doc.get('qa',[])
        if not 1<=len(qa)<=3:raise ValueError('choose1–3 actual different supported reading facts, no forced count')
        for i,item in enumerate(qa):
            if not item.get('quote') or body.count(single_paragraph(item['quote']))!=1:raise ValueError('reading support missing or not unique')
            messages=[dict(role='user',content=single_paragraph('请根据短文回答问题。短文：'+body+'问题：'+item['question'])),
                      dict(role='assistant',content=single_paragraph(item['answer']))]
            assert_no_task_markers(messages)
            reading.append(dict(base,id=doc['document_id']+f'-read-fact-{i}',subject='reading',capability='chat',task='read-explicit-source-fact',
                                support_quote=item['quote'],evidence_ids=item.get('evidence_ids',[]),messages=messages))
    return writing,reading

def export_scoped_course(documents_path,scope_policy,out,independent_path=None):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    docs=load_rows(documents_path);writing=[];reading=[]
    policy,policy_sha=load_scope_policy(scope_policy)
    seen_groups=set();seen_parents=set()
    for doc in docs:
        group=doc['similarity_group'];parent=doc['scope_review']['original_work_id']
        if group in seen_groups or parent in seen_parents:continue
        w,r=scoped_teaching_rows(doc,scope_policy);writing.extend(w);reading.extend(r)
        seen_groups.add(group);seen_parents.add(parent)
    report=scoped_readiness(docs,load_rows(independent_path) if independent_path else [],scope_policy)
    report.update(writing_tasks=len(writing),reading_tasks=len(reading),
                  task_marker_counts_all_positions=task_marker_counts(writing+reading),
                  operation_counts=dict(Counter(row['task'] for row in writing+reading)),
                  inputs={str(p):file_sha(p) for p in (documents_path,scope_policy,independent_path) if p is not None})
    out.mkdir(parents=True);write_jsonl(out/'writing.jsonl',writing);write_jsonl(out/'reading.jsonl',reading)
    write_jsonl(out/'documents.jsonl',docs)
    write_jsonl(out/'source-exposure.jsonl',source_exposure(docs,writing+reading))
    report['outputs']={path.name:file_sha(path) for path in out.iterdir() if path.is_file()}
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def task_marker_counts(rows):
    return {label:sum(m['content'].count(label) for row in rows for m in row['messages']
                      if m.get('role') in ('user','assistant')) for label in TASK_LABELS}

def sentence_table(body):
    """Exact consecutive spans. Teacher selects IDs, never rewrites support quotes."""
    result=[]
    for match in re.finditer(r'.*?[。！？!?](?:[”’」』])?|.+$',body):
        if match.group():result.append(dict(id=f'S{len(result)+1:03}',text=match.group(),start=match.start(),end=match.end()))
    if ''.join(row['text'] for row in result)!=body:raise ValueError('sentence segmentation lost text')
    return result

def decode_body_payload(job,raw_text):
    if job['metadata'].get('output_format')!='plain_body':return json.loads(raw_text)
    if not isinstance(raw_text,str) or not raw_text.strip():raise ValueError('empty plain body')
    if raw_text.lstrip().startswith(('{','[','```')):raise ValueError('plain body job returned structured wrapper')
    return dict(title=job['metadata']['title'],paragraphs=[s for s in raw_text.splitlines() if s.strip()],reject_reason='')


def plain_body_format_flags(job,raw_text):
    if job['metadata'].get('output_format')!='plain_body' or not raw_text.strip():return []
    first=raw_text.strip().splitlines()[0].strip(' #*《》\t')
    title=job['metadata']['title']
    return ['unexpected_title_heading'] if first in (title,'题目：'+title,'标题：'+title) else []


def parse_body_drafts(jobs_path,outputs_path,out,forbidden_path,external_path=None):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    jobs=load_rows(jobs_path);outputs=load_rows(outputs_path);index={}
    for result in outputs:
        if result['job_id'] in index:raise ValueError('duplicate body result')
        index[result['job_id']]=result
    if set(index)-{j['id'] for j in jobs}:raise ValueError('unknown body result')
    forbidden=json.loads(Path(forbidden_path).read_text(encoding='utf-8'));docs=[];rejects=[]
    for job in jobs:
        flags=[];raw=index.get(job['id'])
        if not raw:rejects.append(dict(job_id=job['id'],flags=['missing_output']));continue
        if raw.get('input_sha256')!=input_sha(job) or raw.get('job_sha256')!=job_sha(job):flags.append('hash_mismatch')
        if raw.get('finish_reason') not in ('eos','stop','eos_token'):flags.append('truncated_output')
        try:
            v=decode_body_payload(job,raw['raw_text']);flags+=plain_body_format_flags(job,raw['raw_text'])
            array_output=job['metadata'].get('paragraphs_output',False);field='paragraphs' if array_output else 'body'
            return_metadata=job['metadata'].get('return_grade_genre',True)
            required=('title',field,'grade','genre','reject_reason') if return_metadata else ('title',field,'reject_reason')
            if not isinstance(v,dict) or not all(k in v for k in required):raise ValueError('missing body schema')
            string_fields=('title','genre','reject_reason') if return_metadata else ('title','reject_reason')
            if not all(isinstance(v[k],str) for k in string_fields):raise ValueError('wrong string type')
            if array_output:
                paragraphs=v['paragraphs']
                if not isinstance(paragraphs,list) or not paragraphs or not all(isinstance(x,str) and x.strip() for x in paragraphs):raise ValueError('invalid paragraphs array')
                expected=job['metadata']['target_paragraphs'];extra=2 if job['metadata'].get('allow_extra_application_short_paragraphs') else 0
                if not expected<=len(paragraphs)<=expected+extra and not job['metadata'].get('paragraph_count_is_advisory'):flags.append('paragraph_count')
                source_body=raw['raw_text'] if job['metadata'].get('output_format')=='plain_body' else '\n\n'.join(paragraphs)
            else:
                if not isinstance(v['body'],str):raise ValueError('wrong body type')
                source_body=v['body'];paragraphs=[x for x in re.split(r'\n\s*\n',source_body) if x.strip()]
            if return_metadata and (type(v['grade']) is not int or v['grade']!=job['metadata']['grade'] or v['genre']!=job['metadata']['genre']):flags.append('assignment_changed')
            if v['reject_reason']:flags.append('teacher_rejected:'+v['reject_reason'])
            body=single_paragraph(source_body);body_flags=quality_flags(body,job['metadata']['grade'])
            legacy_length_flag='grade_length' in body_flags
            if job['metadata'].get('length_is_guidance'):body_flags=[f for f in body_flags if f!='grade_length']
            flags+=body_flags
            if any(name in dumps(v) for name in forbidden):flags.append('heldout_name_leak')
            if any(label in single_paragraph(v['title']) for label in TASK_LABELS):flags.append('task_marker_anywhere')
            if not v['title'] or len(v['title'])>40:flags.append('invalid_title')
            docs.append(dict(document_id=job['id'],body=body,body_raw=source_body,paragraphs_raw=paragraphs,
                             paragraph_characters=[len(single_paragraph(x)) for x in paragraphs],sentence_count=len(sentence_table(body)),
                             title=single_paragraph(v['title']),
                             grade=job['metadata']['grade'],genre=job['metadata']['genre'],body_sha256=sha(body),source_kind='synthetic',
                             legacy_uniform_length_flag=legacy_length_flag,
                             inside_requested_scope_length_guidance=job['metadata']['length_band'][0]<=len(body)<=job['metadata']['length_band'][1],
                             teacher_metadata_not_requested=not return_metadata,
                             source_metadata=job['metadata'],teacher_job_sha256=job_sha(job),teacher_output_sha256=sha(dumps(raw)),
                             quality_flags=sorted(set(flags)),body_review_pass=False,stage='body-candidate',
                             external_leakage_audit_complete=bool(external_path)))
        except (ValueError,TypeError,KeyError) as exc:flags.append(('invalid_plain_body:' if job['metadata'].get('output_format')=='plain_body' else 'invalid_body_json:')+str(exc))
        if flags:rejects.append(dict(job_id=job['id'],flags=sorted(set(flags))))
    grouping=group_documents(docs,load_rows(external_path) if external_path else [])
    out.mkdir(parents=True);write_jsonl(out/'bodies.candidate.jsonl',docs);write_jsonl(out/'raw.outputs.jsonl',outputs);write_jsonl(out/'rejects.jsonl',rejects)
    report=dict(stage='independent-body-review-required',training_ready=False,teacher_jobs=len(jobs),parsed=len(docs),
                mechanical_candidates=sum(not d['quality_flags'] and not d['external_overlap'] for d in docs),body_review_passed=0,
                flags=dict(Counter(flag for r in rejects for flag in r['flags'])),grouping=grouping,
                independent_reviewer_note='An independent AI agent is not a human or expert certification.',
                inputs={str(p):file_sha(p) for p in (jobs_path,outputs_path,forbidden_path,external_path) if p is not None},
                outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def prepare_derivation_jobs(bodies_path,body_reviews_path,out,scope_policy=None):
    """Only independently reviewed actual bodies may request teaching derivatives."""
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    docs=load_rows(bodies_path);reviews=load_rows(body_reviews_path);index={};jobs=[];rejects=[]
    selected_policy,selected_policy_sha=load_scope_policy(scope_policy) if scope_policy is not None else (None,None)
    for review in reviews:
        if review['document_id'] in index:raise ValueError('duplicate independent body review')
        index[review['document_id']]=review
    for doc in docs:
        review=index.get(doc['document_id'])
        if sha(doc['body'])!=doc['body_sha256']:raise ValueError('changed body')
        approved=(review and review.get('body_sha256')==doc['body_sha256'] and review.get('independent_of_teacher') is True
                  and review.get('reviewer') and review.get('accept') is True and review.get('issues')==[]
                  and all(review.get('rubric',{}).get(k) is True for k in DRAFT_RUBRIC))
        if doc['quality_flags'] or doc.get('external_overlap') or not approved:
            rejects.append(dict(document_id=doc['document_id'],reason='body mechanical/independent review not passed'));continue
        table=sentence_table(doc['body'])
        prompt=('以下正文已冻结。本轮只据这篇正文制作教学派生，不能改正文或添加原文没有的情节。'
                '输出唯一JSON {outline:[3到5个实际内容要点],material_brief:40至90字具体素材梗概,'
                'qa:[{question,answer,evidence_ids:[句ID]}共3条],reject_reason:空字符串或具体原因}。'
                '三题问三个不同、正文明确写出的事实，主体一致；不猜未说明的动机、科学原因、具体数字或道理。'
                'answer为直接从所选证据复制的短语，不额外加标点。每题选择一个句ID或连续几个句ID，三个问题的证据ID不得重叠。'
                '不要自己输出quote，引文将由程序复制原句，不能改字、换人称、换标点、颠倒句序。'
                '如果正文不足三个不同可回答事实，给reject_reason，不能编。提纲和素材也只概括已写内容，不补动机或成功结果。'
                '标题：'+doc['title']+'；正文原句表：'+dumps(table))
        profile=None
        if selected_policy is not None:
            operations=doc.get('teaching_operations',['full','read_facts'])
            profile=dict(scope_policy_sha256=selected_policy_sha,qa_min=1,qa_max=2 if len(doc['body'])<140 else 3,
                         include_outline='outline' in operations,include_material='expand' in operations,
                         material_min=15,material_max=min(90,len(doc['body'])-1),
                         extractive_answer_required=False,allow_shared_evidence=True,
                         purpose='Only selected real teaching goals; no automatic7 derived rows per source.')
            fields='qa和reject_reason'
            if profile['include_outline']:fields+='、outline（按正文的实际要点列简明提纲）'
            if profile['include_material']:fields+=f'、material_brief（{profile["material_min"]}至{profile["material_max"]}字，且比正文短的真实素材）'
            prompt=('给定一篇已冻结且独立复核的正文，只制作本轮指定教学任务，不改原文、不编情节。'
                    f'输出唯一JSON，仅含{fields}。qa含1至{profile["qa_max"]}个{{question,answer,evidence_ids:[句ID]}}。'
                    '问不同的明确事实，答案可自然简短转述，不猜没有写出的动机、原因或数字。证据只来自正文原句，不能借标题添加事实。'
                    '每题选一个句ID或连续句ID，引文由程序原样复制，自己不要写quote。不同事实可以用同一句支持，不能把同一问题换问法凑数。'
                    '若无任何可支持的事实，可qa空并在reject_reason说明，不能编答案；本轮没要求的提纲/素材不要生成。'
                    '标题：'+doc['title']+'；正文原句表：'+dumps(table))
        jobs.append(dict(id='derive-'+doc['document_id'],task='writing_extract_derivatives',system=EXTRACT_SYSTEM,prompt=prompt,
                         max_new_tokens=1100,temperature=.2,metadata=dict(stage='candidate',document_id=doc['document_id'],
                         body_sha256=doc['body_sha256'],sentences=table,independent_body_reviewer=review['reviewer'],
                         body_review_sha256=sha(dumps(review)),derivatives_need_separate_semantic_review=True,
                         derivation_profile=profile)))
    out.mkdir(parents=True);write_jsonl(out/'jobs.derivatives.jsonl',jobs);write_jsonl(out/'excluded.jsonl',rejects)
    report=dict(stage='derivative-generation-candidate',training_ready=False,jobs=len(jobs),excluded=len(rejects),
                inputs={str(p):file_sha(p) for p in (bodies_path,body_reviews_path)},outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def prepare_body_review_jobs(bodies_path,scope_policy,out):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    policy,policy_sha=load_scope_policy(scope_policy);docs=load_rows(bodies_path);jobs=[]
    for doc in docs:
        payload=dict(document_id=doc['document_id'],title=doc['title'],paragraphs=doc['paragraphs_raw'],body_sha256=doc['body_sha256'],
                     intended_grade=doc['grade'],requested_genre=doc['genre'],source_card=doc['source_metadata'].get('content_brief'),
                     observed_characters=len(doc['body']),observed_paragraph_characters=doc['paragraph_characters'])
        prompt=('逐篇审查真实生成正文，不写修改版，不替作者补理由或结局。它是文字情境下的虚构小学作品，不是图像识别；'
                '故事人物能看景物，不代表模型曾输入图片。评价真实文本是否适龄、体裁目的是否一致、人物是谁说谁做、前后因果与事实、是否循环及目标是否实际收束。'
                '童话拟人和合理比喻可保留，不能机械当现实动物知识错误；真实常识不能反改成伪科学。'
                '短写话/简洁便条可有用，不按统一作文长下限否定；区分完整文书与缺称呼事项落款的正文，缺少句号等可轻修格式与实质内容错误分开。'
                '不能因内容来自教师或格式好就全通过。按本文实际目的选择artifact_scope，不因想凑高年级数量改grade。'
                '输出唯一JSON {decision:"accept"|"minor_edit"|"reject",actual_genre:六类之一,artifact_scope:给定scope之一,'
                'rubric:{指定键:布尔},issues:[{key,quote,reason}],scope_reason:具体说明}。'
                'issues的quote必须逐字来自正文或标题；缺信息可写空quote但说明缺什么，不捏造证据。'
                'minor_edit需指出实际字词/格式小修；严重因果、人物身份、科学错或目标不完整则reject，不承诺稍加字数就好。'
                'rubric键：'+dumps(DRAFT_RUBRIC)+'；体裁：'+dumps(GENRES)+'；scope：'+dumps(policy['artifact_scopes'])+'。候选：'+dumps(payload))
        jobs.append(dict(id='body-review-'+doc['document_id'],task='review_writing_body',system=REVIEW_SYSTEM,prompt=prompt,
                         max_new_tokens=1100,temperature=.1,metadata=dict(stage='candidate',document_id=doc['document_id'],
                         body_sha256=doc['body_sha256'],scope_policy_sha256=policy_sha,
                         review_is_same_teacher_model_not_independent_audit=True)))
    out.mkdir(parents=True);write_jsonl(out/'jobs.body-review.jsonl',jobs)
    report=dict(stage='same-teacher-body-review-required',training_ready=False,jobs=len(jobs),max_new_tokens=sum(j['max_new_tokens'] for j in jobs),
                independent_stratified_full_reading_still_required=True,
                inputs={str(p):file_sha(p) for p in (bodies_path,scope_policy)},outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def body_receipt_flags(value,doc,scopes):
    """Protocol/evidence deficiencies belong to the receipt, not the prose."""
    if not isinstance(value,dict):return ['review_object_required']
    flags=[]
    if value.get('decision') not in ('accept','minor_edit','reject'):flags.append('invalid_decision')
    if value.get('actual_genre') not in GENRES:flags.append('invalid_actual_genre')
    if value.get('artifact_scope') not in scopes:flags.append('invalid_artifact_scope')
    rubric=value.get('rubric',{})
    if not isinstance(rubric,dict) or any(type(rubric.get(k)) is not bool for k in DRAFT_RUBRIC):flags.append('incomplete_rubric')
    if not isinstance(value.get('scope_reason'),str) or not value['scope_reason'].strip():flags.append('missing_scope_reason')
    issues=value.get('issues')
    if not isinstance(issues,list):flags.append('invalid_issues');issues=[]
    for issue in issues:
        if not isinstance(issue,dict) or issue.get('key') not in DRAFT_RUBRIC or not all(isinstance(issue.get(k),str) for k in ('quote','reason')):
            flags.append('invalid_issue');continue
        if not issue['reason'].strip():flags.append('missing_issue_reason')
        if issue['quote'] and issue['quote'] not in doc['body'] and issue['quote'] not in doc['title']:flags.append('unsupported_issue_quote')
    if value.get('decision')=='accept' and (issues or any(rubric.get(k) is not True for k in DRAFT_RUBRIC)):flags.append('accept_inconsistent_with_rubric')
    if value.get('decision') in ('minor_edit','reject') and not issues:flags.append('nonaccept_missing_evidence')
    return sorted(set(flags))


def parse_body_reviews(bodies_path,jobs_path,outputs_path,scope_policy,out,independent_path=None):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    policy,policy_sha=load_scope_policy(scope_policy)
    docs={d['document_id']:d for d in load_rows(bodies_path)};jobs=load_rows(jobs_path);raws=load_rows(outputs_path);index={}
    for raw in raws:
        if raw['job_id'] in index:raise ValueError('duplicate review output')
        index[raw['job_id']]=raw
    if set(index)-{j['id'] for j in jobs}:raise ValueError('unknown review output')
    receipts=[]
    for job in jobs:
        meta=job['metadata'];doc=docs[meta['document_id']];raw=index.get(job['id']);flags=[];value=None;decision=None
        if meta['body_sha256']!=doc['body_sha256'] or sha(doc['body'])!=doc['body_sha256'] or meta['scope_policy_sha256']!=policy_sha:raise ValueError('review source changed')
        if not raw:flags.append('missing_output')
        else:
            if raw.get('input_sha256')!=input_sha(job) or raw.get('job_sha256')!=job_sha(job):flags.append('review_hash_mismatch')
            if raw.get('finish_reason') not in ('eos','stop','eos_token'):flags.append('truncated_review')
            try:
                value=json.loads(raw['raw_text'])
                if isinstance(value,dict) and value.get('decision') in ('accept','minor_edit','reject'):decision=value['decision']
                flags+=body_receipt_flags(value,doc,policy['artifact_scopes'])
            except (ValueError,TypeError):flags.append('invalid_review_json')
        receipts.append(dict(document_id=doc['document_id'],body_sha256=doc['body_sha256'],decision_readable=decision,
                             receipt_valid=not flags,receipt_flags=sorted(set(flags)),value=value,job_id=job['id'],
                             teacher_output_sha256=sha(dumps(raw)) if raw else None,same_teacher_model=True,independent_review=False,
                             body_accepted_by_this_parser=False))
    comparisons=[]
    if independent_path:
        independent=load_rows(independent_path);by_id={r['document_id']:r for r in receipts}
        for review in independent:
            receipt=by_id.get(review['document_id'])
            if not receipt or receipt['body_sha256']!=review['body_sha256']:raise ValueError('independent review body mismatch')
            comparisons.append(dict(document_id=review['document_id'],body_sha256=review['body_sha256'],
                                    teacher_decision=receipt['decision_readable'],teacher_receipt_valid=receipt['receipt_valid'],
                                    independent_decision=review['decision'],independent_reason=review.get('issue_or_reason'),
                                    decision_agrees=receipt['decision_readable']==review['decision']))
    out.mkdir(parents=True);write_jsonl(out/'receipts.actual.jsonl',receipts);write_jsonl(out/'independent-comparison.jsonl',comparisons)
    report=dict(stage='teacher-body-review-ingest-not-content-certification',training_ready=False,jobs=len(jobs),
                decision_readable=sum(r['decision_readable'] is not None for r in receipts),
                readable_decisions=dict(Counter(r['decision_readable'] for r in receipts)),valid_receipts=sum(r['receipt_valid'] for r in receipts),
                valid_decisions=dict(Counter(r['decision_readable'] for r in receipts if r['receipt_valid'])),
                receipt_flags=dict(Counter(f for r in receipts for f in r['receipt_flags'])),independent_compared=len(comparisons),
                independent_teacher_confusion=dict(Counter(str(r['teacher_decision'])+' -> '+r['independent_decision'] for r in comparisons)),
                invalid_receipt_is_not_body_rejection=True,inputs={str(p):file_sha(p) for p in (bodies_path,jobs_path,outputs_path,scope_policy,independent_path) if p},
                outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report


def source_exposure(docs,rows):
    """Planned row ledger, not a claim about the trainer's actual sample ledger."""
    by_doc={d['document_id']:d for d in docs};result={}
    for row in rows:
        doc=by_doc[row['document_id']];parent=row.get('original_work_id',doc.get('original_work_id',doc['document_id']))
        entry=result.setdefault(parent,dict(original_work_id=parent,document_ids=[],task_rows=0,operation_counts={},
            whole_body_literal_occurrences_user=0,whole_body_literal_occurrences_assistant=0,
            row_ids=[],actual_trainer_presentations=None,warning='row-bound source exposure; literal occurrence counts omit partial/paraphrased exposure'))
        if doc['document_id'] not in entry['document_ids']:entry['document_ids'].append(doc['document_id'])
        entry['task_rows']+=1;entry['row_ids'].append(row['id']);kind=row['task']
        entry['operation_counts'][kind]=entry['operation_counts'].get(kind,0)+1
        for message in row['messages']:
            if message['role'] in ('user','assistant'):
                entry['whole_body_literal_occurrences_'+message['role']]+=message['content'].count(doc['body'])
    return [result[k] for k in sorted(result)]


def prepare_length_repairs(bodies_path,source_jobs_path,out):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    docs=load_rows(bodies_path);sources={j['id']:j for j in load_rows(source_jobs_path)};jobs=[];excluded=[]
    for doc in docs:
        source=sources.get(doc['document_id'])
        if not source:raise ValueError('missing source job for repair')
        if doc.get('teacher_job_sha256')!=job_sha(source):raise ValueError('source job changed after generation')
        if sha(doc['body'])!=doc['body_sha256']:raise ValueError('source body changed')
        if source['metadata'].get('repair_round',0)>=1:
            excluded.append(dict(document_id=doc['document_id'],reason='one repair already used'));continue
        lo,hi=source['metadata']['length_band'];actual=len(doc['body'])
        if actual>=lo:
            excluded.append(dict(document_id=doc['document_id'],reason='not shorter than lower bound'));continue
        if doc.get('external_overlap') or any(f not in ('grade_length','paragraph_count') for f in doc['quality_flags']):
            excluded.append(dict(document_id=doc['document_id'],reason='other mechanical failure needs separate diagnosis'));continue
        target=source['metadata'].get('target_body_characters',(lo+hi)//2)
        prompt=(source['prompt']+'\n下面是本任务的真实首次输出，尚未合格，不可当金标。程序实际计正文'+str(actual)+
                f'字，少于下限{lo}字，至少差{lo-actual}字；距目标{target}还差{max(0,target-actual)}字。'
                '各原段实际字数：'+dumps(doc.get('paragraph_characters',[]))+'。'
                '这是唯一一次修订。按本题原体裁补足具体观察、人物动作/对话、实际步骤或活动安排；'
                '保留正确事实，发现原有不清之处需具体改正；不能复制同句、灌道理、加无关描写或万能结尾凑数。'
                '幻想必须实际收束一个目标，应用文保完整对应文种。重新输出完整JSON，不只给补写部分。原正文：'+doc['body_raw'])
        metadata=dict(source['metadata'],stage='candidate',repair_round=1,repair_parent_job_id=source['id'],
                      repair_parent_body_sha256=doc['body_sha256'],original_work_id=source['metadata'].get('original_work_id',source['id']),
                      actual_prior_characters=actual,minimum_character_deficit=lo-actual)
        jobs.append(dict(source,id='repair1-'+source['id'],prompt=prompt,metadata=metadata))
    out.mkdir(parents=True);write_jsonl(out/'jobs.repairs.jsonl',jobs);write_jsonl(out/'excluded.jsonl',excluded)
    report=dict(stage='one-repair-candidate',training_ready=False,jobs=len(jobs),one_repair_limit=True,
                inputs={str(p):file_sha(p) for p in (bodies_path,source_jobs_path)},outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def parse_derivatives(bodies_path,jobs_path,outputs_path,out,forbidden_path):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    bodies={d['document_id']:d for d in load_rows(bodies_path)};jobs=load_rows(jobs_path);outputs=load_rows(outputs_path);index={}
    for raw in outputs:
        if raw['job_id'] in index:raise ValueError('duplicate derivative output')
        index[raw['job_id']]=raw
    if set(index)-{j['id'] for j in jobs}:raise ValueError('unknown derivative output')
    forbidden=json.loads(Path(forbidden_path).read_text(encoding='utf-8'));docs=[];rejects=[];quotes_copied=0
    for job in jobs:
        flags=[];raw=index.get(job['id']);doc=bodies[job['metadata']['document_id']]
        if not raw:rejects.append(dict(job_id=job['id'],flags=['missing_output']));continue
        try:
            if raw.get('input_sha256')!=input_sha(job) or raw.get('job_sha256')!=job_sha(job):raise ValueError('derivative hash mismatch')
            if raw.get('finish_reason') not in ('eos','stop','eos_token'):raise ValueError('truncated output')
            if sha(doc['body'])!=doc['body_sha256'] or doc['body_sha256']!=job['metadata']['body_sha256']:raise ValueError('source body mismatch')
            table=sentence_table(doc['body'])
            if table!=job['metadata']['sentences']:raise ValueError('sentence source mismatch')
            v=json.loads(raw['raw_text']);profile=job['metadata'].get('derivation_profile')
            outline=v.get('outline',[]) if profile else v['outline'];brief=v.get('material_brief','') if profile else v['material_brief']
            items=v['qa'];reason=v['reject_reason']
            if not isinstance(reason,str) or reason:flags.append('teacher_rejected')
            outline_required=not profile or profile['include_outline'];material_required=not profile or profile['include_material']
            if outline_required and (not isinstance(outline,list) or not (2 if profile else 3)<=len(outline)<=5 or not all(isinstance(x,str) and x.strip() for x in outline)):raise ValueError('invalid outline')
            min_material,max_material=(profile['material_min'],profile['material_max']) if profile else (40,90)
            if material_required and (not isinstance(brief,str) or not min_material<=len(single_paragraph(brief))<=max_material):flags.append('invalid_material')
            min_qa,max_qa=(profile['qa_min'],profile['qa_max']) if profile else (3,3)
            if not isinstance(items,list) or not min_qa<=len(items)<=max_qa:raise ValueError('invalid QA count')
            lookup={s['id']:(i,s) for i,s in enumerate(table)};used=set();qa=[]
            for item in items:
                if not all(isinstance(item.get(k),str) and item[k].strip() for k in ('question','answer')):raise ValueError('invalid QA text')
                ids=item['evidence_ids']
                if not isinstance(ids,list) or not ids or len(ids)!=len(set(ids)) or not set(ids)<=set(lookup):raise ValueError('invalid evidence IDs')
                positions=[lookup[sid][0] for sid in ids]
                if positions!=list(range(positions[0],positions[0]+len(positions))):raise ValueError('nonconsecutive evidence IDs')
                if used.intersection(ids) and (not profile or not profile['allow_shared_evidence']):flags.append('overlapping_evidence')
                used.update(ids);start=lookup[ids[0]][1]['start'];end=lookup[ids[-1]][1]['end'];quote=doc['body'][start:end]
                if quote!=''.join(lookup[sid][1]['text'] for sid in ids):raise ValueError('quote construction mismatch')
                quotes_copied+=1
                if item['answer'] not in quote and (not profile or profile['extractive_answer_required']):flags.append('answer_not_extractive')
                qa.append(dict(item,quote=quote,quote_start=start,quote_end=end))
            if any(name in dumps(v) for name in forbidden):flags.append('heldout_name_leak')
            if any(label in single_paragraph(dumps(v)) for label in TASK_LABELS):flags.append('task_marker_anywhere')
            candidate=dict(doc,outline=outline,material_brief=brief,qa=qa,edits=[],body_review_pass=True,semantic_review_pass=False,
                           derivation_teacher_job_sha256=job_sha(job),derivation_teacher_output_sha256=sha(dumps(raw)),
                           derivation_original=v,quality_flags=sorted(set(doc['quality_flags']+flags)),stage='derivative-candidate')
            docs.append(candidate)
        except (ValueError,TypeError,KeyError) as exc:flags.append('invalid_derivative:'+str(exc))
        if flags:rejects.append(dict(job_id=job['id'],flags=sorted(set(flags))))
    out.mkdir(parents=True);write_jsonl(out/'documents.candidate.jsonl',docs);write_jsonl(out/'rejects.jsonl',rejects)
    write_jsonl(out/'raw.outputs.jsonl',outputs)
    report=dict(stage='derivative-independent-review-required',training_ready=False,jobs=len(jobs),documents=len(docs),
                mechanical_candidates=sum(not d['quality_flags'] for d in docs),literal_quotes_copied_from_source=quotes_copied,
                flags=dict(Counter(f for r in rejects for f in r['flags'])),
                inputs={str(p):file_sha(p) for p in (bodies_path,jobs_path,outputs_path,forbidden_path)},
                outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def decode_legacy_plain_editor(raw_text):
    if not isinstance(raw_text,str) or not raw_text.strip():raise ValueError('empty plain editor output')
    text=raw_text.strip()
    for prefix,decision in (('拒绝校对：','reject'),('需要重写：','needs_rewrite')):
        if text.startswith(prefix):
            reason=text[len(prefix):].strip()
            if not reason:raise ValueError('plain rejection lacks reason')
            return dict(decision=decision,paragraphs=[],reason=reason)
    if text.startswith(('{','[','```')) or '<think>' in text or '</think>' in text:raise ValueError('plain editor returned structured/thinking wrapper')
    return dict(decision='light_edit',paragraphs=[line for line in raw_text.splitlines() if line.strip()],reason='')


def parse_legacy_edits(jobs_path,outputs_path,sources_path,out,forbidden_path):
    """Keep actual student originals, every character diff and teacher rejections."""
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    jobs=load_rows(jobs_path);outputs=load_rows(outputs_path);sources={s['document_id']:s for s in load_rows(sources_path)};index={}
    for raw in outputs:
        if raw['job_id'] in index:raise ValueError('duplicate legacy output')
        index[raw['job_id']]=raw
    if set(index)-{j['id'] for j in jobs}:raise ValueError('unknown legacy output')
    forbidden=json.loads(Path(forbidden_path).read_text(encoding='utf-8'));docs=[];rejects=[];diffs=[]
    for job in jobs:
        raw=index.get(job['id']);source=sources[job['metadata'].get('source_editor_job_id',job['id'])];flags=[]
        if not raw:rejects.append(dict(job_id=job['id'],flags=['missing_output']));continue
        try:
            if raw.get('input_sha256')!=input_sha(job) or raw.get('job_sha256')!=job_sha(job):raise ValueError('legacy hash mismatch')
            if raw.get('finish_reason') not in ('eos','stop','eos_token'):raise ValueError('truncated legacy output')
            if sha(source['teacher_body'])!=job['metadata']['teacher_body_sha256']:raise ValueError('deidentified source changed')
            plain=job['metadata'].get('protocol')=='legacy-body-plain-v3'
            v=decode_legacy_plain_editor(raw['raw_text']) if plain else json.loads(raw['raw_text'])
            simple=job['metadata'].get('protocol')=='legacy-body-simple-v2' or plain
            if simple:
                if not isinstance(v,dict) or v.get('decision') not in ('light_edit','reject','needs_rewrite') or not isinstance(v.get('reason'),str):raise ValueError('invalid simple editor decision/reason')
                if v['decision'] in ('reject','needs_rewrite'):
                    rejects.append(dict(job_id=job['id'],flags=['teacher_rejected'],teacher_decision=v['decision'],reason=v['reason'],teacher_output_sha256=sha(dumps(raw))));continue
                # The simple protocol does not ask for a title or edit declarations.
                # Retain the source title as provenance, never certify it as a gold query.
                v=dict(v,title=source['teacher_title'],edits=[],reject_reason='')
            if not isinstance(v,dict) or not all(k in v for k in ('title','paragraphs','edits','reject_reason')):raise ValueError('legacy body schema missing')
            if not isinstance(v['reject_reason'],str):raise ValueError('invalid rejection reason')
            if v['reject_reason']:
                rejects.append(dict(job_id=job['id'],flags=['teacher_rejected'],reason=v['reject_reason'],teacher_output_sha256=sha(dumps(raw))));continue
            if not isinstance(v['paragraphs'],list) or not v['paragraphs'] or not all(isinstance(x,str) and x.strip() for x in v['paragraphs']):raise ValueError('invalid legacy paragraphs')
            if not isinstance(v['title'],str):raise ValueError('invalid title type')
            if not v['title'].strip():flags.append('invalid_title')
            if not re.search(r'[\u4e00-\u9fffA-Za-z]',source['teacher_title']) or source['teacher_title'] in ('（字）','(字)'):
                flags.append('source_title_uninformative')
            if not isinstance(v['edits'],list) or not all(isinstance(e,dict) and all(isinstance(e.get(k),str) for k in ('before','after','reason')) for e in v['edits']):raise ValueError('invalid edit entries')
            body_raw=raw['raw_text'] if plain else '\n\n'.join(v['paragraphs']);body=single_paragraph(body_raw);original=source['teacher_body']
            if plain:flags+=plain_body_format_flags(job,raw['raw_text'])
            grade=int(source['source_grade'][-1]) if source['source_grade'] in ('G01','G02','G03','G04','G05') else None
            # Source grade is provenance, never a fabricated curriculum target or a length gate.
            if grade:flags += [f for f in quality_flags(body,grade) if f!='grade_length']
            if any(n in body or n in v['title'] for n in forbidden):flags.append('heldout_name_leak')
            if any(label in single_paragraph(v['title']) for label in TASK_LABELS):flags.append('task_marker_anywhere')
            for redaction in source['deidentification']:
                if redaction['before'] in body or redaction['before'] in v['title']:flags.append('deidentified_identity_restored')
            replay=original;declarations_valid=True
            for e in v['edits']:
                if not e['reason'].strip() or (e['before'] and e['before'] not in original) or (e['after'] and single_paragraph(e['after']) not in body):declarations_valid=False
                if e['before'] and e['before'] in replay:replay=replay.replace(e['before'],e['after'],1)
                elif not e['before']:declarations_valid=False
            opcodes=SequenceMatcher(None,original,body,autojunk=False).get_opcodes()
            changes=[dict(kind=kind,before=original[a:b],after=body[x:y],before_start=a,before_end=b,after_start=x,after_end=y) for kind,a,b,x,y in opcodes if kind!='equal']
            ratio=SequenceMatcher(None,original,body,autojunk=False).ratio()
            diff=dict(document_id=job['id'],source_body_sha256=sha(original),edited_body_sha256=sha(body),teacher_declared_edits=v['edits'],
                      declarations_individually_supported=None if simple else declarations_valid,declaration_replay_matches_body=None if simple else single_paragraph(replay)==body,
                      teacher_declarations_requested=not simple,teacher_decision=v.get('decision'),teacher_reason=v.get('reason'),
                      similarity_ratio=ratio,substantial_change_needs_attention=ratio<.8,complete_character_changes=changes,
                      title_before=source['teacher_title'],title_after=v['title'])
            diffs.append(diff)
            docs.append(dict(document_id=job['id'],original_work_id=source['legacy_id'],title=v['title'],body=body,body_raw=body_raw,
                             paragraphs_raw=v['paragraphs'],body_sha256=sha(body),source_kind='legacy-student-research',source_grade=source['source_grade'],
                             grade=grade,genre='unclassified-pending-independent-review',grade_verified_from_source=source['grade_verified_from_source'],
                             source_metadata=job['metadata'],source_legacy_body_sha256=source['original_legacy_body_sha256'],
                             teacher_input_body_sha256=sha(original),teacher_job_sha256=job_sha(job),teacher_output_sha256=sha(dumps(raw)),
                             edits=v['edits'],teacher_reason=v.get('reason'),teacher_decision=v.get('decision'),
                             source_title_is_unverified=True,original_title_unknown=source.get('original_title_unknown',False),
                             query_regenerated_required=source.get('original_title_unknown',False),
                             character_diff_sha256=sha(dumps(diff)),quality_flags=sorted(set(flags)),
                             stage='legacy-edited-candidate',semantic_review_pass=False,license=source['license'],attribution=source['attribution']))
        except (ValueError,TypeError,KeyError) as exc:flags.append('invalid_legacy_output:'+str(exc))
        if flags:rejects.append(dict(job_id=job['id'],flags=sorted(set(flags))))
    out.mkdir(parents=True);write_jsonl(out/'documents.candidate.jsonl',docs);write_jsonl(out/'character-diffs.jsonl',diffs)
    write_jsonl(out/'rejects.jsonl',rejects);write_jsonl(out/'raw.outputs.jsonl',outputs)
    report=dict(stage='independent-source-edit-review-required',training_ready=False,jobs=len(jobs),edited_candidates=len(docs),
                teacher_rejected=sum(r['flags']==['teacher_rejected'] for r in rejects),
                flags=dict(Counter(f for r in rejects for f in r['flags'])),source_grade_counts=dict(Counter(d['source_grade'] for d in docs)),
                source_grade_not_length_inference=True,substantial_edit_candidates=sum(d['substantial_change_needs_attention'] for d in diffs),
                inputs={str(path):file_sha(path) for path in (jobs_path,outputs_path,sources_path,forbidden_path)},
                outputs={path.name:file_sha(path) for path in out.iterdir() if path.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def parse_stage(jobs_path,outputs_path,out,forbidden_path,external_path=None):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    jobs=load_rows(jobs_path); outputs=load_rows(outputs_path)
    index={}
    for row in outputs:
        if row['job_id'] in index:raise ValueError('duplicate teacher output '+row['job_id'])
        index[row['job_id']]=row
    job_ids=[j['id'] for j in jobs]
    if len(set(job_ids))!=len(job_ids):raise ValueError('duplicate job id')
    if set(index)-set(job_ids):raise ValueError('unknown output job ids')
    forbidden=json.loads(Path(forbidden_path).read_text(encoding='utf-8'))
    docs=[]; rejects=[]
    for job in jobs:
        if job['id'] not in index:
            rejects.append(dict(job_id=job['id'],flags=['missing_output']));continue
        doc,flags=parse_output(job,index[job['id']],forbidden)
        if doc:docs.append(doc)
        if flags:rejects.append(dict(job_id=job['id'],flags=flags))
    external=load_rows(external_path) if external_path else []
    grouping=group_documents(docs,external)
    for doc in docs:doc['external_leakage_audit_complete']=bool(external_path)
    reviews=[review_job(d) for d in docs if not d['quality_flags'] and not d['external_overlap']]
    diversity=diversity_jobs(docs)
    out.mkdir(parents=True)
    write_jsonl(out/'documents.candidate.jsonl',docs)
    write_jsonl(out/'rejects.jsonl',rejects)
    write_jsonl(out/'jobs.review.jsonl',reviews)
    write_jsonl(out/'jobs.diversity.jsonl',diversity)
    write_jsonl(out/'raw.outputs.jsonl',outputs)
    report=dict(stage='candidate',training_ready=False,total_jobs=len(jobs),parsed_documents=len(docs),review_jobs=len(reviews),
                rejected_or_missing=len(rejects),grouping=grouping,external_leakage_audit_complete=bool(external_path),
                diversity_jobs=len(diversity),diversity_max_new_tokens=sum(j['max_new_tokens'] for j in diversity),
                inputs={str(p):file_sha(p) for p in (jobs_path,outputs_path,forbidden_path)},
                flags=dict(Counter(flag for r in rejects for flag in r['flags'])))
    if external_path:report['inputs'][str(external_path)]=file_sha(external_path)
    report['outputs']={p.name:file_sha(p) for p in out.iterdir() if p.is_file()}
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8')
    return report

def finalize_stage(documents_path,review_jobs_path,review_outputs_path,out,independent_path=None,diversity_jobs_path=None,diversity_outputs_path=None,scope_policy=None):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    docs=load_rows(documents_path); jobs=load_rows(review_jobs_path); outputs=load_rows(review_outputs_path)
    job_by_id={j['id']:j for j in jobs}; by_document={}; raw_reviews=[]
    if len(job_by_id)!=len(jobs):raise ValueError('duplicate review job')
    seen=set()
    for output in outputs:
        oid=output.get('job_id')
        if oid in seen:raise ValueError('duplicate review output')
        seen.add(oid); job=job_by_id.get(oid)
        if not job:raise ValueError('unknown review output')
        if output.get('input_sha256')!=input_sha(job) or output.get('job_sha256')!=job_sha(job) or output.get('finish_reason') not in ('stop','eos','eos_token'):continue
        try:value=json.loads(output['raw_text'])
        except (ValueError,TypeError):continue
        by_document[job['metadata']['document_id']]=(job,value)
        raw_reviews.append(output)
    for doc in docs:
        pair=by_document.get(doc['document_id']); accepted=False
        if pair:
            job,review=pair
            if job['metadata']['body_sha256']==doc['body_sha256']:accepted=accept_review(doc,review)
            doc['semantic_review']=review
        doc['semantic_review_pass']=accepted
    diversity=apply_diversity(docs,load_rows(diversity_jobs_path) if diversity_jobs_path else [],
                             load_rows(diversity_outputs_path) if diversity_outputs_path else [])
    audits=load_rows(independent_path) if independent_path else []
    report=readiness(docs,audits,scope_policy)
    report['diversity_review']=diversity
    rows=[]; readings=[]; used_groups=set();used_parents=set()
    policy,policy_sha=load_scope_policy(scope_policy) if scope_policy is not None else (None,None)
    # One chosen representative per similarity group, not multiple near-copies.
    for doc in sorted(docs,key=lambda d:d['document_id']):
        if policy is not None:
            if not _scope_qualified(doc,policy,policy_sha):continue
        elif not doc['semantic_review_pass'] or not doc['diversity_review_pass'] or doc['quality_flags'] or doc.get('external_overlap'):continue
        parent=doc.get('scope_review',{}).get('original_work_id',doc.get('original_work_id',doc['document_id']))
        if parent in used_parents:continue
        if doc['similarity_group'] in used_groups:continue
        used_groups.add(doc['similarity_group']);used_parents.add(parent)
        w,r=derivative_rows(doc,scope_policy);rows.extend(w);readings.extend(r)
    out.mkdir(parents=True)
    write_jsonl(out/'documents.reviewed.jsonl',docs)
    write_jsonl(out/'independent-audit.required.jsonl',audit_selection(docs))
    write_jsonl(out/'reviews.raw.jsonl',outputs)
    write_jsonl(out/'writing.candidate.jsonl',rows)
    write_jsonl(out/'reading.candidate.jsonl',readings)
    ledger=source_exposure(docs,rows+readings);write_jsonl(out/'source-exposure.jsonl',ledger)
    exposure=dict(selected_source_groups=len(used_groups),writing_rows=len(rows),reading_rows=len(readings),
                  operation_counts=dict(Counter(row['task'] for row in rows+readings)),
                  warning='derived rows and source fragments are not independent full works; see per-parent ledger and actual trainer samples',
                  by_split=dict(Counter(r['split'] for r in rows)),
                  writing_message_content_characters=sum(len(m['content']) for r in rows for m in r['messages']),
                  reading_message_content_characters=sum(len(m['content']) for r in readings for m in r['messages']))
    exposure['task_marker_counts_all_user_assistant_positions']=task_marker_counts(rows+readings)
    if any(exposure['task_marker_counts_all_user_assistant_positions'].values()):raise ValueError('task markers in writing/reading model text')
    (out/'exposure.json').write_text(dumps(exposure)+'\n',encoding='utf-8')
    report['inputs']={str(p):file_sha(p) for p in (documents_path,review_jobs_path,review_outputs_path,
                                                independent_path,diversity_jobs_path,diversity_outputs_path,scope_policy) if p is not None}
    report['outputs']={p.name:file_sha(p) for p in out.iterdir() if p.is_file()}
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8')
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='stage',required=True)
    parse=sub.add_parser('parse');parse.add_argument('--jobs',type=Path,required=True);parse.add_argument('--outputs',type=Path,required=True)
    parse.add_argument('--forbidden',type=Path,required=True);parse.add_argument('--external-documents',type=Path)
    final=sub.add_parser('finalize');final.add_argument('--documents',type=Path,required=True);final.add_argument('--review-jobs',type=Path,required=True)
    final.add_argument('--review-outputs',type=Path,required=True);final.add_argument('--independent-audit',type=Path)
    final.add_argument('--diversity-jobs',type=Path);final.add_argument('--diversity-outputs',type=Path)
    final.add_argument('--scope-policy',type=Path)
    draft=sub.add_parser('parse-body');draft.add_argument('--jobs',type=Path,required=True);draft.add_argument('--outputs',type=Path,required=True)
    draft.add_argument('--forbidden',type=Path,required=True);draft.add_argument('--external-documents',type=Path)
    derive=sub.add_parser('derive-jobs');derive.add_argument('--bodies',type=Path,required=True);derive.add_argument('--body-reviews',type=Path,required=True)
    derive.add_argument('--scope-policy',type=Path)
    derivative_parse=sub.add_parser('parse-derivatives');derivative_parse.add_argument('--bodies',type=Path,required=True)
    derivative_parse.add_argument('--jobs',type=Path,required=True);derivative_parse.add_argument('--outputs',type=Path,required=True);derivative_parse.add_argument('--forbidden',type=Path,required=True)
    repair=sub.add_parser('repair-jobs');repair.add_argument('--bodies',type=Path,required=True);repair.add_argument('--source-jobs',type=Path,required=True)
    legacy=sub.add_parser('parse-legacy-edits');legacy.add_argument('--jobs',type=Path,required=True);legacy.add_argument('--outputs',type=Path,required=True)
    legacy.add_argument('--sources',type=Path,required=True);legacy.add_argument('--forbidden',type=Path,required=True)
    scoped=sub.add_parser('export-scope');scoped.add_argument('--documents',type=Path,required=True);scoped.add_argument('--scope-policy',type=Path,required=True)
    scoped.add_argument('--independent-audit',type=Path)
    body_review=sub.add_parser('body-review-jobs');body_review.add_argument('--bodies',type=Path,required=True);body_review.add_argument('--scope-policy',type=Path,required=True)
    body_receipts=sub.add_parser('parse-body-reviews');body_receipts.add_argument('--bodies',type=Path,required=True);body_receipts.add_argument('--jobs',type=Path,required=True)
    body_receipts.add_argument('--outputs',type=Path,required=True);body_receipts.add_argument('--scope-policy',type=Path,required=True);body_receipts.add_argument('--independent-audit',type=Path)
    for p in (parse,final,draft,derive,derivative_parse,repair,legacy,scoped,body_review,body_receipts):p.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.stage=='parse':result=parse_stage(args.jobs,args.outputs,args.out,args.forbidden,args.external_documents)
    elif args.stage=='parse-body':result=parse_body_drafts(args.jobs,args.outputs,args.out,args.forbidden,args.external_documents)
    elif args.stage=='derive-jobs':result=prepare_derivation_jobs(args.bodies,args.body_reviews,args.out,args.scope_policy)
    elif args.stage=='parse-derivatives':result=parse_derivatives(args.bodies,args.jobs,args.outputs,args.out,args.forbidden)
    elif args.stage=='repair-jobs':result=prepare_length_repairs(args.bodies,args.source_jobs,args.out)
    elif args.stage=='parse-legacy-edits':result=parse_legacy_edits(args.jobs,args.outputs,args.sources,args.out,args.forbidden)
    elif args.stage=='export-scope':result=export_scoped_course(args.documents,args.scope_policy,args.out,args.independent_audit)
    elif args.stage=='body-review-jobs':result=prepare_body_review_jobs(args.bodies,args.scope_policy,args.out)
    elif args.stage=='parse-body-reviews':result=parse_body_reviews(args.bodies,args.jobs,args.outputs,args.scope_policy,args.out,args.independent_audit)
    else:result=finalize_stage(args.documents,args.review_jobs,args.review_outputs,args.out,args.independent_audit,args.diversity_jobs,args.diversity_outputs,args.scope_policy)
    print(dumps(result))

if __name__=='__main__':main()
