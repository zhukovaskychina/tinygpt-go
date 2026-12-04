#!/usr/bin/env python3
"""Anonymous offline content review. Measurement failures are NOT student zeros.

prepare -> frozen jobs -> private teacher worker -> score -> independent audit.
No checkpoint loading, inference, external API, training or automatic release.
"""
import argparse
from collections import Counter,defaultdict
from datetime import datetime
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import shutil

CAPS=('chat','essay','cot')
TAGS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
SYSTEM='''你是匿名学生输出的离线内容审稿员，不猜模型身份，不使用或重建旧金标。只输出一个JSON，不要Markdown。
逐项阅读实际用户、此前真实模型历史和本轮actual_output；允许正确同义表达。作文按题意、全文因果/人称/数字/结尾/重复评，不用字数标点当质量；显式推导每一步都要检查。
依据rubric每项给严格bool。evidence只选程序提供的sentence_catalog中的sentence_id，每项至少一条output证据，总体至少一条history证据；解释它如何支持该项，不重写引文。程序会拷贝原句。
未生成/空输出不能accept。数学、科学事实或字源不把你的意见当独立oracle，不确定该项为false并列issue。不要修改学生回答。
输出恰含decision(accept/reject),checks(所有criterion:bool),evidence([{criterion,sentence_id,explanation}]),issues([{criterion,evidence_index:从0计,explanation}]),requires_independent_oracle(bool)。任何false项必须有对应issue，accept要求全部true且issues为空。'''


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def strict_json(text):
    def pairs(items):
        result={}
        for k,v in items:
            if k in result:raise ValueError('duplicate JSON key')
            result[k]=v
        return result
    return json.loads(text,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
def read_jsonl(path):return [strict_json(s) for s in Path(path).read_text(encoding='utf-8-sig').splitlines() if s.strip()]
def write_json(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
def write_jsonl(path,rows):
    with Path(path).open('x',encoding='utf-8',newline='\n') as f:
        for row in rows:f.write(dumps(row)+'\n')
def has_marker(text):return isinstance(text,str) and any(tag in text for tag in TAGS)


def sentences(text,prefix,source,message_index=None):
    if not isinstance(text,str) or not text:return []
    records=[];start=0
    for match in re.finditer(r'[。！？；\n]',text):
        end=match.end()
        if text[start:end].strip():records.append(dict(id=f'{prefix}s{len(records)+1}',source=source,message_index=message_index,start=start,end=end,quote=text[start:end]))
        start=end
    if text[start:].strip():records.append(dict(id=f'{prefix}s{len(records)+1}',source=source,message_index=message_index,start=start,end=len(text),quote=text[start:]))
    return records


def source_turns(raw,persona):
    required={'dataset','index','messages','predictions','generation_raw','stops','task_labels','contract_violations'}
    if not required<=set(raw):raise ValueError('source raw lacks required observed history/output/stop fields')
    ms=raw['messages'];n=len(ms)//2
    if not ms or len(ms)%2 or any(m.get('role')!=('user' if i%2==0 else 'assistant') or not isinstance(m.get('content'),str) for i,m in enumerate(ms)):
        raise ValueError('source case roles invalid')
    if any(len(raw[k])!=n for k in ('predictions','generation_raw','stops')):raise ValueError('source rolling observation count differs from case')
    if not isinstance(raw['contract_violations'],list):raise ValueError('source contract violations must be recorded as a list')
    history=[];turns=[];case_errors=[]
    if raw['task_labels']!='strip':case_errors.append('historical_keep_is_not_current_contract')
    if any(has_marker(persona[k]) for k in persona):case_errors.append('persona_task_marker')
    for i in range(n):
        user=ms[2*i]['content'];observed=raw['generation_raw'][i];output=observed.get('text');prediction=raw['predictions'][i]
        history.append(dict(role='user',content=user))
        if not isinstance(prediction,str):raise ValueError('actual rolling prediction must be recorded')
        if observed.get('not_generated') is True:
            if output is not None or prediction!='':raise ValueError('skipped history observation contradicts raw output')
        elif not isinstance(output,str) or prediction!=output.strip():raise ValueError('rolling history differs from actual evaluator strip-only output')
        stop=observed.get('stop')
        if stop!=raw['stops'][i] or stop not in ('eos','newline','length_cap','input_contract_violation'):raise ValueError('missing/inconsistent observed model stop')
        if (stop=='input_contract_violation')!=(observed.get('not_generated') is True):raise ValueError('skipped history and observed stop disagree')
        if observed.get('not_generated') is not True:
            if type(observed.get('tokens'))!=int or observed['tokens']<0 or type(observed.get('effective_limit'))!=int or observed['effective_limit']<1:
                raise ValueError('observed token count/effective limit missing')
            if stop in ('eos','newline') and observed['tokens']>=observed['effective_limit']:raise ValueError('claimed model stop conflicts with effective cap')
            if stop=='length_cap' and observed['tokens']!=observed['effective_limit']:raise ValueError('observed cap and token count disagree')
        errors=[]
        if has_marker(user) or any(has_marker(m['content']) for m in history):errors.append('task_marker_in_actual_input')
        if has_marker(output):errors.append('task_marker_in_raw_output')
        if observed.get('not_generated') is True:errors.append('polluted_history_not_generated')
        if not isinstance(output,str) or not output.strip():errors.append('empty_or_absent_model_output')
        if any(not m['content'].strip() for m in history):errors.append('empty_prior_model_history')
        if stop=='length_cap':errors.append('observed_length_cap')
        if stop=='input_contract_violation':errors.append('observed_input_contract_violation')
        case_errors.extend(errors)
        catalog=[]
        for j,m in enumerate(history,1):catalog.extend(sentences(m['content'],f'h{j}', 'history',j))
        catalog.extend(sentences(output,f'o{i+1}','output'))
        turns.append(dict(assistant_turn=i+1,actual_history=copy_json(history),actual_output=output,
                          observation=copy_json(observed),input_was_generated=observed.get('not_generated') is not True,
                          sentence_catalog=catalog,deterministic_contract_errors=errors,
                          strict_observed_stop=stop in ('eos','newline') and observed.get('not_generated') is not True))
        history.append(dict(role='assistant',content=prediction))
    if raw['contract_violations']:case_errors.append('evaluator_recorded_model_contract_violation')
    return turns,sorted(set(case_errors))


def copy_json(value):return json.loads(dumps(value))


def prepare(raw_path,summary_path,rubric_path,persona_path,out,not_a_model_eval=False,freeze_manifest=None):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    raw_path,summary_path,rubric_path,persona_path=map(Path,(raw_path,summary_path,rubric_path,persona_path))
    rubric=strict_json(rubric_path.read_text(encoding='utf-8'));summary=strict_json(summary_path.read_text(encoding='utf-8'))
    frozen=strict_json(Path(freeze_manifest or rubric_path.parent/'manifest.json').read_text(encoding='utf-8'))
    if frozen.get('rubric_sha256')!=sha(rubric_path):raise ValueError('rubric differs from pre-frozen manifest')
    if datetime.fromisoformat(summary['finished_at']).utcoffset() is None:raise ValueError('source run has no timezone completion evidence')
    if set(rubric['rubrics'])!=set(CAPS):raise ValueError('exact chat/essay/cot rubric required')
    for value in rubric['rubrics'].values():
        if not value['criteria'] or len(set(value['criteria']))!=len(value['criteria']) or any(not isinstance(c,str) or not c for c in value['criteria']):raise ValueError('invalid frozen criterion list')
    loaded=strict_json(persona_path.read_text(encoding='utf-8-sig'));persona={k:loaded[k] for k in ('name','city','grade','father')}
    if any(not isinstance(v,str) or not v for v in persona.values()):raise ValueError('invalid persona')
    jobs=[];mapping=[];case_keys=defaultdict(list);seen=set();counts=Counter()
    for line,raw in enumerate(read_jsonl(raw_path),1):
        cap=raw.get('dataset')
        if cap not in CAPS:continue
        index=raw.get('index')
        if type(index)!=int or index<0 or (cap,index) in seen:raise ValueError('duplicate/invalid source case index')
        seen.add((cap,index));counts[cap]+=1
        users=[m['content'] for m in raw['messages'] if m['role']=='user']
        case_id=digest(dict(capability=cap,index=index,user_sequence=users))
        case_keys[cap].append(case_id);turns,contract_errors=source_turns(raw,persona)
        if summary.get('task_labels')!='strip':contract_errors.append('source_summary_not_current_strip_contract')
        for turn in turns:
            payload=dict(case_id=case_id,capability=cap,assistant_turn=turn['assistant_turn'],persona=persona,
                         actual_history=turn['actual_history'],actual_output=turn['actual_output'],observed_generation=turn['observation'],
                         input_was_generated=turn['input_was_generated'],sentence_catalog=turn['sentence_catalog'],
                         rubric=rubric['rubrics'][cap],deterministic_contract_errors=turn['deterministic_contract_errors'])
            prompt=dumps(payload);input_hash=digest(dict(system=SYSTEM,prompt=prompt))
            job=dict(id='content-review-'+input_hash[:32],task='review-anonymous-comprehensive-content-v1',system=SYSTEM,prompt=prompt,
                     max_new_tokens=4096,temperature=0,metadata=dict(input_sha256=input_hash,capability=cap,
                       case_id=case_id,case_index=index,assistant_turn=turn['assistant_turn'],rubric_sha256=sha(rubric_path),
                       purpose='NOT_A_MODEL_EVAL' if not_a_model_eval else 'anonymous_real_student_content_review'))
            jobs.append(job);mapping.append(dict(job_id=job['id'],case_id=case_id,capability=cap,case_index=index,
                assistant_turn=turn['assistant_turn'],source_line=line,source_raw_row_sha256=digest(raw),
                deterministic_contract_errors=contract_errors,strict_observed_stop=turn['strict_observed_stop'],
                output_characters=len(turn['actual_output']) if isinstance(turn['actual_output'],str) else None))
    for cap in CAPS:
        expected=summary.get('six',{}).get(cap,{}).get('rows')
        if type(expected)!=int or counts[cap]!=expected or expected<1 or {index for c,index in seen if c==cap}!=set(range(expected)):
            raise ValueError('source summary/cases incomplete for '+cap)
        if not not_a_model_eval and expected<100:raise ValueError('formal content matrix needs >=100 cases per capability')
    if len({j['id'] for j in jobs})!=len(jobs):raise ValueError('nonunique review job')
    out.mkdir(parents=True)
    write_jsonl(out/'jobs.jsonl',jobs);write_jsonl(out/'mapping.private.jsonl',mapping)
    for source,name in [(raw_path,'source.raw.private.jsonl'),(summary_path,'source.summary.private.json'),(rubric_path,'rubric.json'),(persona_path,'persona.private.json')]:shutil.copyfile(source,out/name)
    contract={k:summary.get(k) for k in ('dtype','decode','task_labels','six_format')}
    contract['code_sha256']={Path(k).name:v for k,v in summary.get('inputs_sha256',{}).items() if Path(k).suffix=='.py'}
    manifest=dict(schema='anonymous-content-review-v1',purpose='NOT_A_MODEL_EVAL' if not_a_model_eval else 'real_student_review_preparation',
      deployment=False,final_gate_ready=False,teacher_review_is_not_expert_certification=True,
      rubric_sha256=sha(rubric_path),persona_sha256=sha(persona_path),source_raw_sha256=sha(raw_path),source_summary_sha256=sha(summary_path),
      case_keys={k:sorted(v) for k,v in case_keys.items()},case_manifest_sha256=digest({k:sorted(v) for k,v in case_keys.items()}),
      evaluation_contract_sha256=digest(contract),source_model_sha256=summary.get('model_sha256'),jobs=len(jobs),case_counts=dict(counts),
      teacher_worker_sha256=sha(Path(__file__).with_name('teacher_course_worker.py')),
      preparer_sha256=sha(__file__),files={p.name:sha(p) for p in out.iterdir()},
      measurement_policy='Missing/invalid teacher receipts are unscorable, NOT student errors. Actual model contract failures are separately deterministic.',
      teacher_protocol='teacher_course_worker.py compatible input_sha256 and full job_sha256; sentence IDs resolve to original program-copied quotes; no gold answers supplied')
    write_json(out/'manifest.json',manifest);return manifest


def validate_receipt(job,receipt):
    expected_input=digest(dict(system=job['system'],prompt=job['prompt']))
    if job['metadata']['input_sha256']!=expected_input or receipt.get('input_sha256')!=expected_input or receipt.get('job_sha256')!=digest(job) or receipt.get('job_id')!=job['id']:
        raise ValueError('teacher input/job dual SHA or job ID mismatch')
    if receipt.get('finish_reason')!='eos' or type(receipt.get('completion_tokens'))!=int or not 0<receipt['completion_tokens']<job['max_new_tokens']:
        raise ValueError('teacher EOS missing or output reached generation cap')
    result=strict_json(receipt['raw_text']);payload=strict_json(job['prompt']);criteria=payload['rubric']['criteria']
    if not isinstance(result,dict) or set(result)!={'decision','checks','evidence','issues','requires_independent_oracle'}:raise ValueError('incomplete/extra teacher review fields')
    checks=result['checks']
    if not isinstance(checks,dict) or set(checks)!=set(criteria) or any(type(v)!=bool for v in checks.values()):raise ValueError('complete strict bool rubric required')
    if type(result['requires_independent_oracle'])!=bool:raise ValueError('independent oracle flag must be bool')
    evidence=result['evidence'];issues=result['issues']
    if not isinstance(evidence,list) or not evidence or not isinstance(issues,list):raise ValueError('evidence/issues lists required')
    catalog={s['id']:s for s in payload['sentence_catalog']};covered=defaultdict(set);resolved=[]
    for item in evidence:
        if not isinstance(item,dict):raise ValueError('evidence must contain structured sentence-ID records')
        if item.get('criterion') not in checks or item.get('sentence_id') not in catalog or not isinstance(item.get('explanation'),str) or not item['explanation'].strip():raise ValueError('unknown sentence ID/criterion or missing evidence explanation')
        source=catalog[item['sentence_id']]
        if 'quote' in item and item['quote']!=source['quote']:raise ValueError('teacher quote differs from actual original sentence')
        original=payload['actual_output'] if source['source']=='output' else payload['actual_history'][source['message_index']-1]['content']
        if original[source['start']:source['end']]!=source['quote']:raise ValueError('sentence catalog is not exact actual evidence')
        covered[item['criterion']].add(source['source']);resolved.append(dict(item,quote=source['quote'],source=source['source'],message_index=source['message_index']))
    if set(covered)!=set(criteria) or not any('history' in sources for sources in covered.values()):raise ValueError('every criterion and actual history need evidence')
    if isinstance(payload['actual_output'],str) and payload['actual_output'].strip() and any('output' not in covered[c] for c in criteria):raise ValueError('every criterion requires actual output sentence evidence')
    all_pass=all(checks.values())
    if result['decision']!=('accept' if all_pass else 'reject') or (all_pass and issues):raise ValueError('decision/criteria/issues conflict')
    if all_pass and (not isinstance(payload['actual_output'],str) or not payload['actual_output'].strip() or not payload['input_was_generated']):raise ValueError('accept without actual generated output')
    issue_criteria=set()
    for issue in issues:
        if not isinstance(issue,dict):raise ValueError('issues must contain structured criterion/evidence records')
        c=issue.get('criterion');index=issue.get('evidence_index')
        if c not in checks or checks[c] or type(index)!=int or not 0<=index<len(evidence) or evidence[index]['criterion']!=c or not isinstance(issue.get('explanation'),str) or not issue['explanation'].strip():raise ValueError('invalid issue/evidence linkage')
        issue_criteria.add(c)
    if issue_criteria!={c for c,v in checks.items() if not v}:raise ValueError('every failed criterion requires an issue')
    return dict(result,resolved_evidence=resolved)


def score(prepared,receipts_path,out,teacher_meta=None,teacher_manifest=None):
    prepared=Path(prepared);out=Path(out)
    if out.exists():raise FileExistsError(out)
    manifest=strict_json((prepared/'manifest.json').read_text(encoding='utf-8'))
    for name,expected in manifest['files'].items():
        if sha(prepared/name)!=expected:raise ValueError('frozen preparation changed: '+name)
    jobs=read_jsonl(prepared/'jobs.jsonl');mapping=read_jsonl(prepared/'mapping.private.jsonl');byid={j['id']:j for j in jobs}
    if len(byid)!=len(jobs) or len({x['job_id'] for x in mapping})!=len(mapping) or set(byid)!={x['job_id'] for x in mapping}:raise ValueError('preparation has duplicate/missing jobs')
    provenance_errors=[];teacher_identity=None
    if manifest['purpose']!='NOT_A_MODEL_EVAL':
        if teacher_meta is None or teacher_manifest is None:provenance_errors.append('real review needs teacher run metadata and verified teacher manifest')
        else:
            try:
                tm=strict_json(Path(teacher_meta).read_text(encoding='utf-8'));teacher_identity=sha(teacher_manifest)
                teacher=strict_json(Path(teacher_manifest).read_text(encoding='utf-8'))
                if tm.get('jobs_sha256')!=sha(prepared/'jobs.jsonl') or tm.get('model_manifest_sha256')!=teacher_identity or tm.get('worker_sha256')!=manifest['teacher_worker_sha256'] or tm.get('status') not in ('complete','already_complete') or tm.get('completed')!=len(jobs):provenance_errors.append('teacher run/job/model/worker provenance incomplete or mismatched')
                if datetime.fromisoformat(tm['finished_at']).utcoffset() is None:provenance_errors.append('teacher completion timezone missing')
                # This private experiment pins the actual verified resident teacher.
                if teacher.get('repository')!='Qwen/Qwen3.5-9B' or teacher_identity!='45dcede59e01983eaaf809cf8a89ca6334c56920e03e8e31725af54ff2335113' or not teacher.get('files') or any(not re.fullmatch(r'[a-f0-9]{64}',f.get('sha256','')) or type(f.get('bytes'))!=int or f['bytes']<=0 for f in teacher['files']):provenance_errors.append('fixed verified teacher file manifest missing')
            except (OSError,ValueError,KeyError,TypeError) as exc:provenance_errors.append('unavailable teacher provenance: '+str(exc))
    grouped=defaultdict(list);invalid_lines=[]
    with Path(receipts_path).open(encoding='utf-8-sig') as f:
        for line,text in enumerate(f,1):
            if not text.strip():continue
            try:
                item=strict_json(text)
                if not isinstance(item,dict) or not isinstance(item.get('job_id'),str) or not item['job_id']:raise ValueError('invalid teacher receipt envelope/job ID')
                grouped[item['job_id']].append(item)
            except (ValueError,TypeError) as exc:invalid_lines.append(dict(line=line,error=str(exc),raw_line_sha256=hashlib.sha256(text.encode()).hexdigest()))
    duplicates=sorted(str(k) for k,v in grouped.items() if len(v)>1);unknown=sorted(str(k) for k in grouped if k not in byid)
    assessed={};ledger=[]
    for job in jobs:
        jid=job['id'];items=grouped.get(jid,[]);error=None;review=None
        if provenance_errors:error='teacher provenance unavailable'
        elif not items:error='missing teacher receipt'
        elif len(items)!=1:error='duplicate teacher receipts'
        else:
            try:review=validate_receipt(job,items[0])
            except (ValueError,KeyError,TypeError,IndexError) as exc:error=str(exc)
        assessed[jid]=review;ledger.append(dict(job_id=jid,scorable=review is not None,measurement_error=error,review=review))
    cases=defaultdict(list)
    for item in mapping:cases[(item['capability'],item['case_id'])].append(item)
    case_results=[];oracles=[]
    for (cap,case_id),items in cases.items():
        reviews=[assessed[x['job_id']] for x in items];complete=all(x is not None for x in reviews)
        contract_errors=sorted({reason for x in items for reason in x['deterministic_contract_errors']})
        content=all(all(x['checks'].values()) for x in reviews) if complete else None
        strict=False if contract_errors else (content and all(x['strict_observed_stop'] for x in items) if complete else None)
        criteria=list(strict_json(byid[items[0]['job_id']]['prompt'])['rubric']['criteria'])
        criterion_values={c:all(x['checks'][c] for x in reviews) if complete else None for c in criteria}
        needs_oracle=cap=='cot' or any(x and x['requires_independent_oracle'] for x in reviews)
        if needs_oracle:oracles.append(dict(capability=cap,case_id=case_id,reason='teacher opinion is not independent arithmetic/factual oracle'))
        case_results.append(dict(capability=cap,case_id=case_id,case_index=items[0]['case_index'],scorable=complete,
          content_pass=content,strict_pass=strict,criteria=criterion_values,deterministic_contract_errors=contract_errors,
          job_ids=[x['job_id'] for x in items],requires_independent_oracle=needs_oracle,
          output_character_counts=[x['output_characters'] for x in items]))
    metrics={}
    for cap in CAPS:
        rows=[c for c in case_results if c['capability']==cap];n=len(rows);known=[c for c in rows if c['content_pass'] is not None]
        passed=sum(c['content_pass'] is True for c in rows);strict_known=[c for c in rows if c['strict_pass'] is not None];strict_passed=sum(c['strict_pass'] is True for c in rows)
        metrics[cap]=dict(cases=n,scorable_cases=len(known),unscorable_cases=n-len(known),coverage_pct=100*len(known)/n,
          known_content_pass_cases=passed,known_content_fail_cases=sum(c['content_pass'] is False for c in rows),
          content_pass_pct=100*passed/n if len(known)==n else None,content_pass_pct_among_scorable=100*passed/len(known) if known else None,
          strict_known_cases=len(strict_known),strict_pass_pct=100*strict_passed/n if len(strict_known)==n else None,
          deterministic_contract_fail_cases=sum(bool(c['deterministic_contract_errors']) for c in rows),
          per_criterion={criterion:dict(pass_cases=sum(c['criteria'][criterion] is True for c in rows),scorable_cases=len(known),
             pass_pct=100*sum(c['criteria'][criterion] is True for c in rows)/n if len(known)==n else None) for criterion in rows[0]['criteria']})
    audit=[];strata=defaultdict(list)
    for item in case_results:
        state='contract_fail' if item['deterministic_contract_errors'] else 'unscorable' if not item['scorable'] else 'content_pass' if item['content_pass'] else 'content_fail'
        strata[(item['capability'],state)].append(item)
    for (cap,state),items in strata.items():
        count=min(len(items),max(5,math.ceil(len(items)*.2))) if state=='content_pass' else len(items)
        for item in sorted(items,key=lambda x:x['case_id'])[:count]:audit.append(dict(capability=cap,stratum=state,case_id=item['case_id'],
          full_actual_turns=[strict_json(byid[jid]['prompt']) for jid in item['job_ids']],
          requirement='Independent reviewer must read complete actual requests/history/output, not only evidence IDs or teacher verdict; no expert certification implied.'))
    out.mkdir(parents=True);write_jsonl(out/'teacher-assessment-ledger.jsonl',ledger);write_jsonl(out/'case-results.jsonl',case_results);write_jsonl(out/'independent-fulltext-audit-plan.jsonl',audit)
    source_summary=strict_json((prepared/'source.summary.private.json').read_text(encoding='utf-8'))
    report=dict(schema='comprehensive-content-score-v1',purpose=manifest['purpose'],rubric_sha256=manifest['rubric_sha256'],persona_sha256=manifest['persona_sha256'],
      case_keys=manifest['case_keys'],case_manifest_sha256=manifest['case_manifest_sha256'],evaluation_contract_sha256=manifest['evaluation_contract_sha256'],
      source_model_sha256=manifest.get('source_model_sha256'),teacher_identity_sha256=teacher_identity,
      teacher_worker_sha256=manifest['teacher_worker_sha256'],
      capabilities=metrics,measurement_complete=not (duplicates or unknown or provenance_errors or invalid_lines) and all(x['scorable'] for x in ledger),
      receipt_anomalies=dict(duplicate_job_ids=duplicates,unknown_job_ids=unknown,invalid_receipt_lines=invalid_lines,provenance_errors=provenance_errors,unscorable_jobs=sum(not x['scorable'] for x in ledger)),
      independent_oracles_required=oracles,independent_fulltext_audit_required=True,judge_calibration_and_independent_review_pending=True,
      final_gate_score=None,final_gate_ready=False,teacher_review_is_not_expert_certification=True,
      raw_legacy_diagnostics={cap:source_summary['six'][cap] for cap in CAPS},
      receipts_sha256=sha(receipts_path),preparation_manifest_sha256=sha(prepared/'manifest.json'),scorer_sha256=sha(__file__),
      policy='Invalid/missing teacher evidence is unscorable, not student zero. Percentage among scorable cases is diagnostic only. Length is logged, never quality.')
    write_json(out/'report.json',report);return report


def compare_reports(baseline,candidate):
    for key in ('purpose','rubric_sha256','persona_sha256','case_manifest_sha256','case_keys','evaluation_contract_sha256','teacher_identity_sha256','teacher_worker_sha256'):
        if baseline.get(key)!=candidate.get(key):raise ValueError('baseline/candidate review contract differs: '+key)
    missing=not baseline['measurement_complete'] or not candidate['measurement_complete'] or any(baseline['capabilities'][cap]['content_pass_pct'] is None or candidate['capabilities'][cap]['content_pass_pct'] is None for cap in CAPS)
    comparisons={};dropped=False
    for cap in CAPS:
        a=baseline['capabilities'][cap];b=candidate['capabilities'][cap]
        if missing:comparisons[cap]=dict(content_delta_pp=None,over_5pp=None);continue
        delta=100*(Fraction(b['known_content_pass_cases'],b['cases'])-Fraction(a['known_content_pass_cases'],a['cases']))
        regression=delta < -5;dropped|=regression
        comparisons[cap]=dict(content_delta_pp=float(delta),over_5pp=regression)
    return dict(comparison='NOT_A_MODEL_EVAL' if baseline['purpose']=='NOT_A_MODEL_EVAL' else 'provisional_same_case_teacher_content_retention',
      capabilities=comparisons,regression_over_5pp=None if missing else dropped,reject_delivery=None if missing else dropped,
      measurement_complete=not missing,status='unscorable_coverage_incomplete' if missing else 'reject_pending_independent_review' if dropped else 'pending_judge_calibration_and_independent_review',
      confirmed_model_regression=False,final_gate_score=None,final_gate_ready=False,
      limitation='Teacher drop is provisional; invalid receipts never count as model failures. No automatic release even without >5pp drop.')


def main():
    ap=argparse.ArgumentParser(description=__doc__);sub=ap.add_subparsers(dest='command',required=True)
    p=sub.add_parser('prepare')
    for name in ('raw','summary','rubric','persona','out'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--freeze-manifest',type=Path);p.add_argument('--not-a-model-eval',action='store_true')
    s=sub.add_parser('score')
    for name in ('prepared','receipts','out'):s.add_argument('--'+name,type=Path,required=True)
    s.add_argument('--teacher-meta',type=Path);s.add_argument('--teacher-manifest',type=Path)
    c=sub.add_parser('compare');c.add_argument('--baseline',type=Path,required=True);c.add_argument('--candidate',type=Path,required=True);c.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    if args.command=='prepare':result=prepare(args.raw,args.summary,args.rubric,args.persona,args.out,args.not_a_model_eval,args.freeze_manifest)
    elif args.command=='score':result=score(args.prepared,args.receipts,args.out,args.teacher_meta,args.teacher_manifest)
    else:
        if args.out.exists():raise FileExistsError(args.out)
        result=compare_reports(strict_json(args.baseline.read_text(encoding='utf-8')),strict_json(args.candidate.read_text(encoding='utf-8')))
        args.out.parent.mkdir(parents=True,exist_ok=True);write_json(args.out,result)
    print(dumps(result))


if __name__=='__main__':main()
