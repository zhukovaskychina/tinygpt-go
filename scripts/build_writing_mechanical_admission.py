"""User-authorized mechanical admission only; no content judgment or rewriting.

Base selected versions are immutable. Only actual paired teacher raw outputs with
natural student-Q source bindings can add previously absent parents.
"""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'data/balanced-writing-v1'
LABELS = ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
BASE_SHA = {'parents.selected.actual.jsonl':'803d2807e1c43505e1c5834c8995bd2fe12b016710b3c628b3b03a8ed948d952',
            'rows.current-candidates.actual.jsonl':'2758532fbd491c4d055aa311101b62ed1b51369aff1deef1402b911b55501632'}
POLICY = 'teacher-distilled-not-independently-content-audited'


def canonical(x): return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
def sha(x): return hashlib.sha256(x if isinstance(x,bytes) else x.encode('utf8')).hexdigest()
def digest(x): return sha(canonical(x))
def rel(p): return str(Path(p).resolve().relative_to(ROOT)).replace('\\','/')
def rows(p): return [json.loads(s) for s in Path(p).read_text(encoding='utf8').splitlines() if s.strip()]
def normalized_body(s): return ''.join(s.split())
def adapt_newline_only(s):
    if '\r' in s: raise ValueError('raw_CR_not_silently_normalized')
    return s.replace('\n','')
def source_ref(p,i,r): return dict(file=rel(p),file_sha256=sha(p.read_bytes()),line_one_based=i,canonical_row_sha256=digest(r))
def require(ok,reason):
    if not ok: raise ValueError(reason)
def scope_kind(s):
    if not s: return 'unknown_not_content_reviewed_for_this_retention'
    if s.startswith('完整'): return 'declared_complete_scope_not_new_certification'
    if '片段' in s or '素材' in s: return 'declared_fragment_or_material'
    if '短写话' in s: return 'declared_short_writing_not_complete_composition_certified'
    return 'other_declared_scope'


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True)
    ap.add_argument('--base',default='data/balanced-writing-v1/current-writing-version-ledger-v5')
    ap.add_argument('--paired',action='append',default=[])
    args=ap.parse_args(); out=ROOT/args.out; base=ROOT/args.base
    require(not out.exists(),'output_exists_refuse_overwrite')
    cache={}; inventory={}
    def read(p,expected=None,key=None):
        p=ROOT/p if not Path(p).is_absolute() else Path(p)
        k=rel(p)
        if k not in cache:
            payload=p.read_bytes();cache[k]=rows(p);inventory[k]=sha(payload)
        require(expected is None or inventory[k]==expected,'source_file_SHA_mismatch:'+k)
        return {r[key]:r for r in cache[k]} if key else cache[k]
    expected_base=BASE_SHA if base.name=='current-writing-version-ledger-v5' else json.loads((base/'summary.json').read_text(encoding='utf8'))['files']
    parents=read(base/'parents.selected.actual.jsonl',expected_base['parents.selected.actual.jsonl'])
    qa=read(base/'rows.current-candidates.actual.jsonl',expected_base['rows.current-candidates.actual.jsonl'])
    require(len({p['parent_document_id'] for p in parents})==len(parents),'base_parent_duplicate')
    original_parent_hashes=[digest(p) for p in parents]; original_qa_hashes=[digest(r) for r in qa]
    heldpath=BASE/'plan/forbidden_entities.json';held=json.loads(heldpath.read_text(encoding='utf8'));require(len(held)==640,'held_pool_not640')
    inventory[rel(heldpath)]=sha(heldpath.read_bytes())
    policy=ROOT/'docs/superpowers/specs/2026-12-04-teacher-distillation-mechanical-admission-override.md'
    inventory[rel(policy)]=sha(policy.read_bytes())
    parent_by_id={p['parent_document_id']:p for p in parents}
    by_raw={p['selected_raw_body_sha256']:p['parent_document_id'] for p in parents}
    by_ws={sha(normalized_body(p['selected_body_for_existing_messages'])):p['parent_document_id'] for p in parents}
    require(len(by_raw)==len(parents) and len(by_ws)==len(parents),'base_body_duplicate_report_before_selection')
    sources=[ROOT/p for p in args.paired] if args.paired else sorted(BASE.glob('body-batch-v*/*paired*/*all*.jsonl'),key=lambda p:(0 if p.parent.parent.name in ('body-batch-v14','body-batch-v15') else 1,rel(p)))
    require(bool(sources),'no_completed_paired_sources')
    decisions=[];new=[]
    for file in sources:
        for line,x in enumerate(read(file),1):
            pid=x.get('parent_document_id');ref=source_ref(file,line,x)
            entry=dict(parent_document_id=pid,source=ref,decision=None)
            # Existing selected content and Qs always win over alternative raw versions.
            if pid in parent_by_id:
                entry.update(decision='already_selected_parent_unchanged',current_body_sha256=parent_by_id[pid]['selected_raw_body_sha256'],alternative_teacher_body_sha256=x.get('body_raw_sha256'))
                decisions.append(entry);continue
            try:
                j=x['job'];raw=x['raw'];m=j['metadata'];q=x['question'];body=x['body_raw'];qr=x['full_proposed_question_record']
                require(j['task']=='writing_body_draft' and m.get('output_format')=='plain_body','unsupported_teacher_output_contract')
                require(pid==m.get('original_work_id')==qr.get('parent_document_id'),'parent_identity_mismatch')
                require(body==raw['raw_text'] and sha(body)==x['body_raw_sha256'],'raw_body_SHA_mismatch')
                require(raw['job_id']==j['id'] and raw['job_sha256']==digest(j),'job_binding_mismatch')
                require(raw['input_sha256']==digest({'system':j['system'],'prompt':j['prompt']}),'actual_teacher_input_SHA_mismatch')
                require(read(x['source_jobs_file'],x['source_jobs_file_sha256'],'id')[j['id']]==j,'source_job_row_mismatch')
                require(read(x['source_raw_file'],x['source_raw_file_sha256'],'job_id')[j['id']]==raw,'source_raw_row_mismatch')
                require(read(x['source_question_file'],x['source_question_file_sha256'],'parent_document_id')[pid]==qr,'source_question_row_mismatch')
                require(q==qr['final_question'] and sha(q)==x['question_sha256']==qr['final_question_sha256'],'question_SHA_mismatch')
                require(qr.get('question_is_teacher_generation_prompt') is False,'not_a_student_question_binding')
                # Qs were frozen before generation, so their body-SHA placeholder
                # is legitimately null. Bind the actual completed paired row to
                # the exact same frozen card, job, parent and proposed messages.
                require(qr.get('actual_body_sha256') in (None,sha(body)),'question_to_actual_raw_body_SHA_mismatch')
                require(qr.get('source_card_id')==m.get('source_card_id') and qr.get('source_card_sha256')==m.get('source_card_sha256'),'question_job_frozen_card_mismatch')
                cardpaths=sorted((ROOT/Path(x['source_question_file']).parents[1]).glob('*frozen*/*cards*.jsonl'))
                cardmatches=[(cp,c) for cp in cardpaths for c in read(cp) if c.get('id')==m['source_card_id'] and digest(c)==m['source_card_sha256']]
                require(bool(cardmatches),'frozen_card_SHA_mismatch')
                eos=raw.get('effective_eos_token_ids');observed=raw.get('observed_stop_token_id')
                require(raw.get('finish_reason')=='eos' and isinstance(eos,list) and eos and all(type(t) is int for t in eos) and type(observed) is int and observed in eos,'incomplete_or_unproven_actual_EOS')
                require(bool(q.strip()) and bool(body.strip()),'empty_Q_or_body')
                require(not body.lstrip().startswith('```'),'plain_body_outer_code_fence')
                adapted=adapt_newline_only(body)
                require(x['proposed_messages']==[dict(role='user',content=q),dict(role='assistant',content=adapted)],'actual_paired_messages_binding_mismatch')
                require('\n' not in q and '\r' not in q,'question_not_single_paragraph')
                text=q+adapted
                require(not any(t in text for t in LABELS),'six_task_label_in_actual_messages')
                require('\ufffd' not in text,'unicode_replacement_character')
                require(not any(t in text for t in held),'held640_in_actual_messages')
                require(not any(ord(t)<32 and t!='\t' for t in text),'control_character_in_actual_messages')
                require('\t' not in text,'tab_in_actual_messages')
                # Estimate only: chars + Go role delimiters/EOS + disclosed persona allowance.
                estimate=len(q)+len(adapted)+9+128
                require(estimate<=2048,'estimated_2048_context_overflow_no_truncation')
                rawhash=sha(body);wshash=sha(normalized_body(adapted))
                duplicate=by_raw.get(rawhash) or by_ws.get(wshash)
                if duplicate:
                    entry.update(decision='duplicate_body_not_new_parent',duplicate_of_parent=duplicate,raw_body_sha256=rawhash,whitespace_removed_body_sha256=wshash)
                    decisions.append(entry);continue
                messages=[dict(role='user',content=q),dict(role='assistant',content=adapted)]
                query=dict(row_id=pid,query=q,query_sha256=sha(q),source=ref,query_status='natural_student_question_source_bound_not_content_audited',approval_bindings=[])
                p=dict(parent_document_id=pid,group='teacher_mechanical_admission',grade=m['grade'],grade_basis=m.get('grade_basis'),genre=m['genre'],artifact_scope=m['artifact_scope'],scope_kind=scope_kind(m['artifact_scope']),title=m.get('title'),selected_raw_body=body,selected_raw_body_sha256=rawhash,selected_body_for_existing_messages=adapted,selected_message_body_sha256=sha(adapted),raw_characters=len(body),message_body_characters=len(adapted),body_content_characters_excluding_whitespace=len(normalized_body(body)),paragraph_LF_count_in_raw=body.count('\n'),query_rows=[query],query_variant_count=1,selected_source=ref,source_job_canonical_sha256=digest(j),source_raw_canonical_sha256=digest(raw),source_question_canonical_sha256=digest(qr),source_job_file=x['source_jobs_file'],source_raw_file=x['source_raw_file'],source_question_file=x['source_question_file'],source_generation_stop=dict(finish_reason=raw['finish_reason'],observed_stop_token_id=observed,effective_eos_token_ids=eos,generated_at=raw.get('generated_at')),adapter='delete_LF_only_explicit_no_other_character_changes',adapter_removed_LF_count=body.count('\n'),content_quality_status=POLICY,historical_review_identity='source may have historical construction reviews; no blind claim; prior holds do not gate admission',full_content_quality_certified=False,independent_plot_work_count_not_proven=True,split='pending unified mechanical source grouping and final split',source_group_key=pid,estimated_context_characters_including_128_persona_allowance=estimate,final_frozen_student_tokenizer_pass=None,final_split_frozen=False,exposure_frozen=False,no_new_fulltext_review=True,no_blind_holdout_claim=True,training_ready=False,deployment=False)
                row=dict(row_id=pid,parent_document_id=pid,messages=messages,messages_canonical_sha256=digest(messages),assistant_body_sha256=sha(adapted),query_sha256=sha(q),grade=m['grade'],scope_kind=p['scope_kind'],group=p['group'],source=ref,source_group_requested='new_teacher_mechanical',query_status=query['query_status'],selected_candidate=True,unselected_reason=None,no_new_query_authored=True,no_blind_holdout_claim=True,split=p['split'],content_quality_status=POLICY,source_generation_stop=p['source_generation_stop'],adapter=p['adapter'],final_frozen_student_tokenizer_pass=None,exposure_frozen=False,training_ready=False,deployment=False)
                parents.append(p);qa.append(row);new.append(pid);parent_by_id[pid]=p;by_raw[rawhash]=pid;by_ws[wshash]=pid
                entry.update(decision='mechanically_admitted_teacher_original',raw_body_sha256=rawhash,adapted_body_sha256=sha(adapted),query_sha256=sha(q),estimated_context_characters=estimate)
            except (ValueError,KeyError) as e: entry.update(decision='mechanical_quarantine',reason=str(e))
            decisions.append(entry)
    require([digest(p) for p in parents[:len(original_parent_hashes)]]==original_parent_hashes,'existing_parent_changed')
    require([digest(r) for r in qa[:len(original_qa_hashes)]]==original_qa_hashes,'existing_QA_changed')
    byq=defaultdict(list);qahash=set();origin_parents=[];origin_rows=[];parentorigin={}
    legacy=read(BASE/'legacy1939-format-only-retained-v1/essays.actual1939.original-messages.jsonl','1df5b8b0d5df40112b287ffe9723ae55a0a0e1a385b21f50265244aad27da6e2')
    legacy_by={x['original_work_id']:x for x in legacy}
    for p in parents:
        pid=p['parent_document_id'];old=pid in legacy_by
        if old:
            require(p['selected_original_messages_unchanged'] and p['selected_raw_body_sha256']==sha(legacy_by[pid]['messages'][1]['content']),'legacy_original_body_changed')
        origin='old' if old else 'new' if pid.startswith('body-v') and p.get('selected_source') else 'unknown'
        parentorigin[pid]=origin
        origin_parents.append(dict(parent_document_id=pid,origin=origin,origin_basis='exact legacy1939 original messages' if old else 'current teacher/new-target source ledger; not init exposure evidence' if origin=='new' else 'source not mechanically classified',selected_parent_canonical_sha256=digest(p),selected_raw_body_sha256=p['selected_raw_body_sha256'],selected_source=p['selected_source'],historical_identity_preserved=True,init_exposure_unknown=True,source_group_key=pid))
    for row in qa:
        messages=row['messages'];pid=row['parent_document_id'];require(row['messages_canonical_sha256']==digest(messages),'current_messages_SHA_mismatch')
        require([m['role'] for m in messages]==['user','assistant'],'current_roles_invalid')
        txt=''.join(m['content'] for m in messages)
        require(not any(t in txt for t in LABELS) and not any(t in txt for t in held),'current_marker_or_held_failure')
        require(not any(t in txt for t in ('\r','\n','\ufffd')),'current_single_paragraph_failure')
        require(digest(messages) not in qahash,'duplicate_QA_row');qahash.add(digest(messages))
        if parentorigin[pid]=='old': require(messages==legacy_by[pid]['messages'],'legacy_original_messages_changed')
        byq[sha(messages[0]['content'])].append(dict(parent_document_id=pid,assistant_sha256=sha(messages[1]['content']),row_id=row['row_id']))
        origin_rows.append(dict(row_id=row['row_id'],parent_document_id=pid,origin=parentorigin[pid],row_canonical_sha256=digest(row),messages_canonical_sha256=digest(messages),source=row['source'],source_group_key=pid))
    conflict=[dict(query_sha256=k,rows=v) for k,v in byq.items() if len({x['assistant_sha256'] for x in v})>1]
    def write_jsonl(name,values):
        with (out/name).open('x',encoding='utf8',newline='\n') as f:
            for x in values: f.write(canonical(x)+'\n')
    out.mkdir(parents=True)
    for name,value in [('parents.selected.actual.jsonl',parents),('rows.current-candidates.actual.jsonl',qa),('source-origin.parents.actual.jsonl',origin_parents),('source-origin.rows.actual.jsonl',origin_rows),('mechanical-admission-decisions.actual.jsonl',decisions),('same-question-different-answer.groups.jsonl',conflict)]:write_jsonl(name,value)
    summary=dict(finished_at=datetime.now().astimezone().isoformat(),base_parents_preserved=len(original_parent_hashes),base_QA_preserved=len(original_qa_hashes),new_source_parents=len(new),unique_source_parent_ids=len(parents),actual_QA_rows=len(qa),candidate_paired_rows_scanned=len(decisions),admission_decisions=dict(Counter(x['decision'] for x in decisions)),quarantine_reasons=dict(Counter(x.get('reason') for x in decisions if x['decision']=='mechanical_quarantine')),origin_parent_counts=dict(Counter(x['origin'] for x in origin_parents)),origin_row_counts=dict(Counter(x['origin'] for x in origin_rows)),grades=dict(Counter(str(p.get('grade')) for p in parents)),scope_counts=dict(Counter(p['scope_kind'] for p in parents)),declared_high_grade_complete_scope_parents=sum(p.get('grade') in (4,5,6) and p['scope_kind']=='declared_complete_scope_not_new_certification' for p in parents),unique_parent_raw_characters=sum(len(p['selected_raw_body']) for p in parents),actual_QA_content_characters=sum(sum(len(m['content']) for m in r['messages']) for r in qa),assistant_exposure_characters=sum(len(r['messages'][1]['content']) for r in qa),same_question_different_answer_groups=len(conflict),same_Q_different_body_is_exposure_not_new_work=True,exact_and_whitespace_removed_body_duplicate_new_parents=0,final_codec_OOV_persona_context_gate_pending=True,context_estimate_policy='characters +9 delimiters/EOS +128 persona allowance; no frozen tokenizer claim',source_files=inventory,content_quality_status_for_new=POLICY,no_content_review_or_edit=True,global_plot_independence_not_certified=True,source_group_split_assignment_pending=True,training_ready=False,deployment=False)
    summary['files']={p.name:sha(p.read_bytes()) for p in sorted(out.glob('*.jsonl'))}
    with (out/'summary.json').open('x',encoding='utf8',newline='\n') as f: f.write(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(canonical({k:v for k,v in summary.items() if k not in ('files','source_files')}))


if __name__=='__main__':main()
