"""Text-only input audit and independent teacher re-answer pilot. No model load."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
SUBJECTS=('物质科学','生命科学','地球与宇宙科学','技术与工程')
CIRCLED='①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳'
LEXICAL=re.compile(r'如图|下图|上图|左图|右图|图示|图片|图中|表中|下表|上表|如表|所示|示意图|统计图|图表')
EXTERNAL=re.compile(r'如(?:下|上)?图|[上下左右]图|图示|图片|看图|见图|所示|下表|上表|如(?:下|上)?表|见表|(?<!平面)(?<!分布)图中|(?<!统计)表中|(?:图|表)\s*[A-F0-9①-⑳]+(?:[.：:、，。\s）)]|$)')
SYSTEM=('独立重新解答给出的科学题，只依据题面和原选项，不猜缺失图片、表格或编号含义。'
        '源题式为单选或判断，判断题也从原选项中选一个。若题意不完整、有多个合理答案或你不确定，明确uncertain=true，不强行选一个。'
        '只输出一个JSON对象：{"selected_options":["A"],"reason":"简短解题理由或不确定原因","confidence":0.8,"uncertain":false}。'
        'selected_options填给定选项id，确定时仅一个，不确定可以为空数组。confidence为0到1的数，uncertain为布尔值。不要Markdown或其他文字。')


def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def read_jsonl(p):return [json.loads(line) for line in Path(p).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
def write_rows(p,rows):
    with Path(p).open('x',encoding='utf-8') as stream:
        for row in rows:stream.write(canonical(row)+'\n')


def inspect_input(row):
    question=row['source_question'];options=row['source_options'];kind=row['question_type']
    if not isinstance(question,str) or not question.strip() or not isinstance(options,list) or not 2<=len(options)<=26 or any(not isinstance(x,str) or not x.strip() for x in options):raise ValueError('unrecognized question/options shape')
    if kind not in ('选择题','判断题') or row['format']!='direct' or type(row['gold_index'])!=int or not 0<=row['gold_index']<len(options):raise ValueError('unsupported actual source answer format')
    if row['gold_option_text']!=options[row['gold_index']]:raise ValueError('source gold index/text mismatch')
    if type(row['grade'])!=int or row['grade'] not in range(1,7) or row['science_subject'] not in SUBJECTS:raise ValueError('unknown grade/subject')
    text=question+'\n'+'\n'.join(options);reasons=[]
    references=[dict(text=m[0],start=m.start(),end=m.end()) for m in EXTERNAL.finditer(text)]
    if references:reasons.append('external_visual_or_table_reference_not_supplied_in_text')
    used=set(''.join(options))&set(CIRCLED);defined=set()
    for match in re.finditer('['+CIRCLED+']',question):
        rest=question[match.end():];definition=re.split('['+CIRCLED+']',rest,maxsplit=1)[0]
        if re.search('[A-Za-z\u4e00-\u9fff]',definition):defined.add(match[0])
    missing=sorted(used-defined,key=CIRCLED.index)
    if missing:reasons.append('numbered_option_premises_missing_from_question')
    return dict(eligible=not reasons,reasons=reasons,external_reference_matches=references,undefined_numbered_references=missing,
                lexical_visual_mentions=sorted(set(LEXICAL.findall(text))),
                judgment_or_single_choice='judgment' if kind=='判断题' else 'single_choice',
                source_semantic_correctness='not_certified',input_scope='question/options text only; no image/table payload supplied')


def make_job(row,source,line,source_sha):
    audit=inspect_input(row)
    if not audit['eligible']:raise ValueError('missing-input row cannot be sent for teacher guessing')
    prompt=canonical(dict(question=row['source_question'],options=[dict(id=chr(65+i),text=text) for i,text in enumerate(row['source_options'])]))
    return dict(id='science-reanswer-'+row['id'],task='independent-science-reanswer',system=SYSTEM,prompt=prompt,temperature=0,max_new_tokens=512,
                metadata=dict(source_path=str(source),source_file_sha256=source_sha,source_line=line,source_row_id=row['id'],source_row_sha256=digest(row),
                              grade=row['grade'],science_subject=row['science_subject'],question_type=row['question_type'],
                              source_gold_index=row['gold_index'],source_gold_option_id=chr(65+row['gold_index']),source_gold_option_text=row['gold_option_text'],
                              source_gold_is_not_independent_truth=True,source_thought_not_sent=True,training_ready=False))


def prepare(source,out,per_cell=2):
    source=Path(source);out=Path(out);out.mkdir(parents=True,exist_ok=False);rows=read_jsonl(source);source_sha=sha(source)
    if not rows or len({row['id'] for row in rows})!=len(rows):raise ValueError('empty/duplicate source IDs')
    cells=defaultdict(list);all_audits=[];quarantine=[];counts=Counter();eligible_counts=Counter();types=Counter();reasons=Counter();lexical=[]
    for line,row in enumerate(rows,1):
        result=inspect_input(row);key=f'grade{row["grade"]}|{row["science_subject"]}';counts[key]+=1;types[row['question_type']]+=1
        item=dict(source_line=line,source_row_id=row['id'],source_row_sha256=digest(row),grade=row['grade'],science_subject=row['science_subject'],
                  question=row['source_question'],options=row['source_options'],audit=result)
        all_audits.append(item)
        if result['lexical_visual_mentions']:lexical.append(item)
        if result['eligible']:eligible_counts[key]+=1;cells[key].append((line,row))
        else:reasons.update(result['reasons']);quarantine.append(dict(**item,original_row=row,training_ready=False))
    selected=[];coverage={}
    for grade in range(1,7):
        for subject in SUBJECTS:
            key=f'grade{grade}|{subject}';pool=sorted(cells[key],key=lambda pair:digest(dict(question=pair[1]['source_question'],options=pair[1]['source_options'])))
            # Prefer two distinct source formats where available, then stable
            # question-hash order. No source answer enters selection priority.
            chosen=[]
            for kind in ('选择题','判断题'):
                match=next((p for p in pool if p[1]['question_type']==kind),None)
                if match and len(chosen)<per_cell:chosen.append(match)
            for pair in pool:
                if len(chosen)>=per_cell:break
                if pair not in chosen:chosen.append(pair)
            selected.extend(chosen);coverage[key]=dict(source=counts[key],text_input_eligible=eligible_counts[key],quarantined=counts[key]-eligible_counts[key],pilot_selected=len(chosen),requested=per_cell)
    jobs=[make_job(row,source,line,source_sha) for line,row in selected]
    selected_rows=[dict(source_line=line,source_row_sha256=digest(row),original_row=row,training_ready=False) for line,row in selected]
    artifacts={'source-input-audit.jsonl':all_audits,'lexical-references.jsonl':lexical,'quarantine.missing-input.jsonl':quarantine,'pilot.sources.jsonl':selected_rows,'teacher.jobs.jsonl':jobs}
    for name,items in artifacts.items():write_rows(out/name,items)
    report=dict(source_path=str(source),source_sha256=source_sha,source_rows=len(rows),actual_question_types=types,actual_gold_index_types=dict(Counter(type(r['gold_index']).__name__ for r in rows)),
                actual_option_counts=dict(Counter(len(r['source_options']) for r in rows)),quarantine_rows=len(quarantine),quarantine_reasons=reasons,
                literal_external_reference_rows=sum(bool(a['audit']['external_reference_matches']) for a in all_audits),
                lexical_visual_mention_rows=len(lexical),eligible_for_text_only_semantic_review=len(rows)-len(quarantine),pilot_rows=len(jobs),grade_subject_coverage=coverage,
                sampling='deterministic question/options hash, one choice and one judgment where possible, fill within same cell; no duplicated rows, no answer-driven selection',
                limitations=['Input-completeness detector is conservative and finite; absence of flagged patterns does not prove all context is complete.',
                             'No source answer or source_thought is visible in system/prompt. Agreement from one teacher is not independent scientific truth.',
                             'Grade and subject labels are original source metadata, not certified curriculum taxonomy. All selected rows require full-text independent human/GPT6 review.',
                             'Pilot uses opened training rows, not a student benchmark or blind test.'],training_ready=False,deployment=False,model_inference_performed=False,
                code_sha256=sha(__file__),files={name:sha(out/name) for name in artifacts})
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');return report


def parse_teacher(text,allowed):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('duplicate JSON key')
            result[key]=value
        return result
    value=json.loads(text,object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
    if not isinstance(value,dict) or set(value)!={'selected_options','reason','confidence','uncertain'}:raise ValueError('response fields')
    selected=value['selected_options'];confidence=value['confidence']
    if not isinstance(selected,list) or len(selected)>1 or any(type(x)!=str or x not in allowed for x in selected):raise ValueError('single-choice option IDs')
    if type(value['uncertain'])!=bool or (not value['uncertain'] and len(selected)!=1):raise ValueError('uncertain/selection contract')
    if not isinstance(value['reason'],str) or not value['reason'].strip() or type(confidence) not in (int,float) or not 0<=confidence<=1:raise ValueError('reason/confidence')
    return value


def prepare_eligible(source,pilot_jobs,out):
    """Same blinded re-answer contract, excluding incomplete/opened pilot rows.

    This is a queue input, never a semantic acceptance or training manifest.
    Teacher reasons remain diagnostic and are never made student targets here.
    """
    source=Path(source);pilot_jobs=Path(pilot_jobs);out=Path(out)
    rows=read_jsonl(source);byid={r['id']:r for r in rows};opened=read_jsonl(pilot_jobs);source_sha=sha(source)
    if len(byid)!=len(rows) or len({j['id'] for j in opened})!=len(opened):raise ValueError('duplicate source/pilot IDs')
    excluded=set()
    for job in opened:
        meta=job['metadata'];identifier=meta['source_row_id']
        if identifier not in byid or meta['source_file_sha256']!=source_sha or meta['source_row_sha256']!=digest(byid[identifier]):raise ValueError('opened pilot does not match frozen source')
        excluded.add(identifier)
    out.mkdir(parents=True,exist_ok=False);jobs=[];exclusions=[];coverage=Counter();source_map=[]
    for line,row in enumerate(rows,1):
        audit=inspect_input(row)
        reason='missing_input' if not audit['eligible'] else 'opened_pilot47' if row['id'] in excluded else None
        if reason:
            exclusions.append(dict(source_row_id=row['id'],source_line=line,source_row_sha256=digest(row),reason=reason,input_audit=audit))
            continue
        job=make_job(row,source,line,source_sha)
        job['metadata'].update(source_document_id=row['document_id'],fact_group_id=row.get('fact_id',row['document_id']),
                               fact_group_basis='original fact_id if supplied, otherwise original document_id',
                               teacher_reason_is_not_student_target=True,independent_full_text_semantic_review_pending=True)
        jobs.append(job);coverage[f'grade{row["grade"]}|{row["science_subject"]}']+=1
        source_map.append(dict(job_id=job['id'],source_line=line,source_row_id=row['id'],source_row_sha256=digest(row),
                               source_document_id=row['document_id'],fact_group_id=job['metadata']['fact_group_id'],grade=row['grade'],science_subject=row['science_subject'],
                               original_gold_index_audit_only=row['gold_index'],original_gold_text_audit_only=row['gold_option_text']))
    if excluded&{j['metadata']['source_row_id'] for j in jobs}:raise AssertionError('opened pilot leaked into full reanswer queue')
    preview=[]
    for grade in range(1,7):
        for subject in SUBJECTS:
            job=next((j for j in jobs if j['metadata']['grade']==grade and j['metadata']['science_subject']==subject),None)
            if job:preview.append(dict(job_id=job['id'],grade_metadata_only=grade,subject_metadata_only=subject,visible_question_options=json.loads(job['prompt'])))
    artifacts={'teacher.jobs.jsonl':jobs,'excluded.source-rows.jsonl':exclusions,'source-map.audit-only.jsonl':source_map,'preview.question-options-only.jsonl':preview}
    for name,items in artifacts.items():write_rows(out/name,items)
    report=dict(schema='science-independent-reanswer-eligible-v1',source_path=str(source),source_sha256=source_sha,source_rows=len(rows),opened_pilot_jobs_sha256=sha(pilot_jobs),
                jobs=len(jobs),unique_source_documents=len({j['metadata']['source_document_id'] for j in jobs}),unique_fact_groups=len({j['metadata']['fact_group_id'] for j in jobs}),
                exclusions=dict(Counter(x['reason'] for x in exclusions)),grade_subject_counts=coverage,preview_rows=len(preview),system_sha256=hashlib.sha256(SYSTEM.encode()).hexdigest(),
                generation=dict(temperature=0,max_new_tokens=512),visible_contract='original question/options ONLY; gold/thought/grade/subject/fact/source metadata never enter prompt',
                intended_student_target='original question plus independently verified direct selected option only; teacher reason is NEVER automatically supervised',
                semantic_acceptance=False,teacher_agreement_is_not_truth=True,independent_full_text_semantic_review_pending=True,training_ready=False,deployment=False,model_inference_performed=False,
                code_sha256=sha(__file__),files={name:sha(out/name) for name in artifacts})
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');return report


def compare(jobs_path,raw_path,out):
    jobs=read_jsonl(jobs_path);raw=read_jsonl(raw_path);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    if len({j['id'] for j in jobs})!=len(jobs):raise ValueError('duplicate job IDs')
    byid=defaultdict(list)
    for receipt in raw:byid[receipt.get('job_id')].append(receipt)
    receipts=[];counts=Counter()
    for job in jobs:
        prompt=json.loads(job['prompt']);allowed={o['id'] for o in prompt['options']};metadata=job['metadata']
        receipt=dict(job_id=job['id'],source=metadata,question=prompt['question'],options=prompt['options'],job_sha256=digest(job),
                     teacher_raw=byid[job['id']],teacher_agreement_is_not_truth=True,independent_full_text_review_required=True,training_ready=False)
        try:
            values=byid[job['id']]
            if len(values)!=1:raise ValueError('missing/duplicate worker receipt')
            value=values[0]
            if value.get('input_sha256')!=digest(dict(system=job['system'],prompt=job['prompt'])) or value.get('job_sha256')!=digest(job):raise ValueError('worker dual SHA mismatch')
            if value.get('finish_reason')!='eos':raise ValueError('worker did not observe EOS')
            answer=parse_teacher(value['raw_text'],allowed);receipt['teacher_answer']=answer
            relation='uncertain' if answer['uncertain'] else 'agreement' if answer['selected_options']==[metadata['source_gold_option_id']] else 'disagreement'
            receipt['relation_to_source_gold']=relation
        except (ValueError,KeyError,TypeError) as error:relation='unscorable';receipt.update(relation_to_source_gold=relation,measurement_error=str(error))
        counts[relation]+=1;receipts.append(receipt)
    write_rows(out/'comparison.receipts.jsonl',receipts)
    report=dict(jobs_sha256=sha(jobs_path),raw_sha256=sha(raw_path),rows=len(jobs),counts=counts,unexpected_receipt_job_ids=sorted(str(k) for k in set(byid)-{j['id'] for j in jobs}),
                teacher_agreement_is_not_independent_truth=True,final_semantic_gate=None,independent_full_text_review_pending=True,training_ready=False,deployment=False,
                comparison_sha256=sha(out/'comparison.receipts.jsonl'),code_sha256=sha(__file__))
    (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');return report


def main():
    p=argparse.ArgumentParser(description=__doc__);commands=p.add_subparsers(dest='command',required=True)
    a=commands.add_parser('prepare');a.add_argument('--source',type=Path,default=ROOT/'data/knowledge-course-v4/train.jsonl');a.add_argument('--out',type=Path,default=ROOT/'data/science-review-pilot-v1');a.add_argument('--per-cell',type=int,default=2)
    a=commands.add_parser('compare');a.add_argument('--jobs',type=Path,required=True);a.add_argument('--raw',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
    a=commands.add_parser('prepare-eligible');a.add_argument('--source',type=Path,default=ROOT/'data/knowledge-course-v4/train.jsonl');a.add_argument('--pilot-jobs',type=Path,default=ROOT/'data/science-review-pilot-v1/teacher.jobs.jsonl');a.add_argument('--out',type=Path,default=ROOT/'data/science-independent-reanswer-full-v1')
    args=p.parse_args()
    if args.command=='prepare':
        if not 1<=args.per_cell<=2:raise ValueError('pilot only: 1–2 per cell')
        result=prepare(args.source,args.out,args.per_cell)
    elif args.command=='prepare-eligible':result=prepare_eligible(args.source,args.pilot_jobs,args.out)
    else:result=compare(args.jobs,args.raw,args.out)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
