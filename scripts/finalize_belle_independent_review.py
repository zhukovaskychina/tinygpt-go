"""Validate frozen manual receipts and archive explicit adjudication changes.

This does not generate judgments, teacher jobs, edited training text or gates.
"""
from collections import Counter
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path

from record_belle_independent_review import OUT,CRITERIA
from prepare_belle_snapshot_candidates import parse,singleline

SOURCE=OUT.parent/'partial76-initial-scan-v2'
EXPECTED_INPUT='665e91fa75055a82e2536b14c84559d2df47dcdf5a9397a2bb4ea203132c2eff'
EXPECTED_PLAN='1d09d9d60643f706703df87d88b99a08a36723da12bb114a0389177d21740209'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(v):return hashlib.sha256(canonical(v).encode()).hexdigest()
def write(path,value):
    with path.open('x',encoding='utf8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')
def write_rows(path,rows):
    with path.open('x',encoding='utf8') as stream:
        for r in rows:stream.write(canonical(r)+'\n')

def main():
    assert sha(OUT/'inputs.actual150.jsonl')==EXPECTED_INPUT and sha(OUT/'plan.json')==EXPECTED_PLAN
    inputs={r['review_index']:r for r in map(json.loads,(OUT/'inputs.actual150.jsonl').read_text(encoding='utf8').splitlines())}
    raws={r['source_row_zero_based']:r for r in map(json.loads,(SOURCE/'records.source.jsonl').read_text(encoding='utf8').splitlines())}
    receipts=[r for p in sorted((OUT/'receipts').glob('main*.jsonl')) for r in map(json.loads,p.read_text(encoding='utf8').splitlines())]
    assert len(receipts)==150 and {r['review_index'] for r in receipts}==set(range(1,151))
    assert len({r['source_record']['conversation_group'] for r in receipts})==150
    for r in receipts:
        source=r['source_record'];assert source==inputs[r['review_index']] and digest(source)==r['source_record_sha256']
        raw=raws[source['source_row_zero_based']];assert digest(raw['row'])==source['source_row_sha256']
        assert parse(raw['row'])==source['original_messages'] and digest(source['original_messages'])==source['original_messages_sha256']
        derived,changes=singleline(source['original_messages']);assert derived==source['messages'] and changes==source['codec_whitespace_edits']
        for e in r['evidence']:
            for loc in e['locations']:assert source[loc['view']][loc['message_index']]['content'][loc['start']:loc['end']]==e['quote']
        assert not r['new_text_edits'] and not r['formal_training_ready']
    destination=OUT/'adjudication-v2';destination.mkdir(exist_ok=False)
    ledger=[];rows=deepcopy(receipts)
    corrections={
      18:('普通焦虑自助建议含深呼吸/活动，不含诊断或危险操作；不能仅因未主动加可信成人提示就判原文不适龄。',['age']),
      21:('普通放松与专业帮助建议不构成疾病诊断；之前对措辞/成人支持的附加要求过严，不以额外偏好判内容失败。',['age','request']),
      79:('自由诗未明确指定行数，原有标点在单段派生仍保诗句；梦想生活为假想不误作现实工作自述，仅换行本身不足判失败。',['whitespace'])}
    # These explicitly read cases actually use an earlier user fact/constraint,
    # rather than merely echoing the latest user or a previous assistant text.
    prior_used={7,54,57,62,83,114,118,120,127,139,144}
    prior_failed={89,133,138}
    prior_goal_only={11,42,97,110,113,117,122,131,142,150}
    state_interval={137,149};own_riddle={148}
    correction_or_switch={124:'停止谜语生成，改回答夏季活动；实际遵从',144:'春天自由诗改秋天诗，主题更新正确；行数另失败'}
    for r in rows:
        i=r['review_index'];r['preliminary_history_label']=r.pop('history_dependency')
        if i in prior_used:dependency='earlier_user_information_used'
        elif i in prior_failed:dependency='earlier_user_constraint_lost'
        elif i in state_interval:dependency='assistant_generated_interval_consistent_secret_not_precommitted'
        elif i in own_riddle:dependency='assistant_riddle_state_unverified'
        elif r['preliminary_history_label']=='assistant_text_dependency' or i in {3,15,26,31,34,41,48,68,69,76,82,84,85,99}:dependency='previous_assistant_text_reference'
        elif i in prior_goal_only:dependency='earlier_user_task_goal_with_current_slot_no_delayed_state_proof'
        else:dependency='latest_user_or_generic_adjacent_response'
        r['history_dependency']=dependency;r['delayed_user_state_test']=i==118
        r['history_opportunity_is_not_content_or_execution_pass']=True
        if i in correction_or_switch:r['latest_intent_update_audit']=correction_or_switch[i];r['checks']['latest_state_correct']=True
        if r['checks']['whitespace_derivation_faithful'] is False:
            r['checks']['whitespace_derivation_faithful']=None
            r['issues']['whitespace_derivation_faithful']='UNVERIFIED_LAYOUT: '+r['issues']['whitespace_derivation_faithful']
            ledger.append(dict(review_index=i,kind='measurement_precision',field='whitespace_derivation_faithful',from_value=False,to_value=None,reason='格式待审/节奏可能变化不一概当已证实语义错误；明确行数要求另按request失败记录。'))
        if i in corrections:
            reason,keys=corrections[i];old=r['decision']
            for key in keys:r['checks'][CRITERIA[key]]=True;r['issues'].pop(CRITERIA[key],None)
            r['decision']='accept';r['adjudication_reason']=reason
            ledger.append(dict(review_index=i,kind='decision_correction',from_value=old,to_value='accept',reason=reason,source_text_changed=False))
        if dependency in {'latest_user_or_generic_adjacent_response','earlier_user_task_goal_with_current_slot_no_delayed_state_proof'} and 'history_usage_correct' not in r['issues']:
            r['checks']['history_usage_correct']=None
        if i==137:r['rule_supervision_requires_new_secret_world']=True
        # Source knowledge, modality, and state/goal axes must remain separate.
        if i==118:r['actual_earlier_user_binding_audit']='route Shanghai->Beijing, two tickets, morning9 preserved at assistant4; execution/booking/email claims still false'
        if i==144:r['actual_earlier_user_binding_audit']='user6 likes films+games; assistant7 returns to asking game preference after user7 gives a film'
        r['adjudication_version']='v2-explicit-fairness-and-dependency-audit'
    write_rows(destination/'reviews.actual150.jsonl',rows)
    supplements=list(map(json.loads,(OUT/'receipts/supplement2.jsonl').read_text(encoding='utf8').splitlines()))
    write_rows(destination/'supplement2.reviews.jsonl',supplements)
    write(destination/'adjudication-ledger.json',ledger)
    summary=dict(created_at=datetime.now().astimezone().isoformat(timespec='seconds'),identity='AI-agent independent full-text review; NOT expert certification or student model evaluation',source_acquisition='all76 successful pages/7600 rows checked, NOT complete200 pages/20k',main_reviewed=150,supplement_reviewed=2,unreviewed_other_dialogue_candidates=2988-150,source_rows_not_semantically_reviewed_by_this_sample=7600-152,main_decisions=dict(Counter(r['decision'] for r in rows)),main_actual_scope=dict(Counter(r['actual_task_scope'] for r in rows)),accepted_actual_scope=dict(Counter(r['actual_task_scope'] for r in rows if r['decision']=='accept')),main_decision_by_turns={str(t):dict(Counter(r['decision'] for r in rows if r['source_record']['turns']==t)) for t in range(2,9)},history_dependency_counts=dict(Counter(r['history_dependency'] for r in rows)),earlier_user_information_used_indices=sorted(prior_used),earlier_user_constraint_failed_indices=sorted(prior_failed),accepted_earlier_user_information_used=[r['review_index'] for r in rows if r['decision']=='accept' and r['review_index'] in prior_used],delayed_explicit_identity_and_route_state_indices=[118],delayed_state_has_fake_execution=True,factual_user_correction_episode_count=0,latest_intent_update_indices=sorted(correction_or_switch),fake_execution_indices=[r['review_index'] for r in rows if r['checks']['no_fake_execution'] is False],unverified_knowledge_indices=[r['review_index'] for r in rows if r['checks']['content_correct_or_supported'] is None],user_state_flag_resolution={'main110':'explicit date/name copied at same turn; unprovided diary activities fabricated','main118':'explicit passenger identity plus earlier route/count retained; fake booking/email','supplement1':'only phrase my name, no actual name given; personality hallucination','supplement2':'my mother is relation phrase, not explicit name/state retention task'},known_independent_math={'main123':'(23+7)*2-6/3=58; original86 wrong','main116':'99*357=35343 correct','supplement2':'4x+7=31 -> x6 correct'},knowledge_caveats=['uncertain named facts/quotes/current values isolated; no HTTP evidence fetched','8844.43/8848 Everest values need year and rock/snow measurement context, not automatically declared gold errors','elementary blue-sky explanation not rejected for advanced-optics omissions','fiction/metaphor not judged as literal science','explicit prior-user facts/constraint binding reported separately from output correctness, tool execution, and generic topic coherence'],source_binding_validation={'frozen_plan':EXPECTED_PLAN,'frozen_input':EXPECTED_INPUT,'all150_unique_ids_and_groups':True,'all150_rawrow_parsed_original_derived_edits_and_quotes_verified':True,'no_user_or_assistant_text_changed':True},sample_is_blind=False,sample_is_population_random=False,population_error_estimate=None,all_six_eight_turn_cases_opened=True,teacher_review=False,student_gate_score=None,formal_training_ready=False,deployment=False,remaining_gates=['other2838 dialogue candidates still unreviewed; this sample cannot approve pool','revise rows require separate explicit source->edit diff and independent re-review, not autoaccept','accept contains expression/reading/games, not all ordinary natural chat; choose pool metadata only','real knowledge needs reliable independent oracles for uncertain names/counts/history/health; fake tools need real fixture execution contract','source whitespace/poem line constraints need final codec-compatible content decisions','fact-correction, delayed user state, ambiguous input, paraphrase and varied multi-turn targets need substantive coverage','formal selected manifest/exposure1-2/group-doc ledger/finaljointvocab actual2048/semantic budget+gates still required','real single-student rolling eval with actual prior model outputs/history ablations, content/state/stop/fullchain required'],inputs_sha256=sha(OUT/'inputs.actual150.jsonl'),files={p.name:sha(p) for p in destination.iterdir() if p.is_file()})
    write(destination/'summary.json',summary)
    print(json.dumps({k:summary[k] for k in ('main_reviewed','supplement_reviewed','main_decisions','history_dependency_counts','accepted_earlier_user_information_used','fake_execution_indices')},ensure_ascii=False))

if __name__=='__main__':main()
