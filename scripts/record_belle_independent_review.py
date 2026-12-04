"""Archive explicitly authored full-text verdicts; never auto-judge content."""
import json
from pathlib import Path
import hashlib
from datetime import datetime

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/course-expansion-sources-v1/belle-viewer-snapshot-v1/independent150-v1'
RUBRIC=json.loads((OUT/'plan.json').read_text(encoding='utf8'))['rubric']
CRITERIA={'input':'input_complete','request':'addresses_actual_request','correct':'content_correct_or_supported','age':'age_appropriate','natural':'natural_chinese','history':'history_usage_correct','state':'latest_state_correct','role':'role_identity_correct','execution':'no_fake_execution','complete':'complete_without_unjustified_repetition','whitespace':'whitespace_derivation_faithful'}

def save(batch,notes,supplement=False):
    source=OUT/('user-state-outside-dialogue.supplement2.jsonl' if supplement else 'inputs.actual150.jsonl')
    rows={r['review_index']:r for r in map(json.loads,source.read_text(encoding='utf8').splitlines())};records=[]
    for n in notes:
        # Explicit notes schema: index, decision, actual_scope, history_type,
        # observation, evidence quotes, false-or-unverified criterion mapping.
        i,decision,scope,history,observation,quotes,issues=n
        r=rows[i];evidence=[]
        for quote in quotes:
            matches=[]
            for view in ('original_messages','messages'):
                for mi,m in enumerate(r[view]):
                    at=m['content'].find(quote)
                    if at>=0:matches.append(dict(view=view,message_index=mi,role=m['role'],start=at,end=at+len(quote)))
            if not quote or not matches:raise ValueError(f'{i}: evidence not exact source quote: {quote}')
            evidence.append(dict(quote=quote,locations=matches))
        checks={k:True for k in RUBRIC};checks['latest_state_correct']=None
        if history in ('none_topic_switch','weak_generic_greeting','no_prior_user_fact_dependency'):checks['history_usage_correct']=None
        for key,issue in issues.items():checks[CRITERIA[key]]=None if issue.startswith('UNVERIFIED:') else False
        if decision=='accept' and any(v is False for v in checks.values()):raise ValueError('accept has failed criterion')
        records.append(dict(review_index=i,reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds'),review_identity='independent AI agent full-text semantic review; not source author, expert certification or student eval',decision=decision,actual_task_scope=scope,history_dependency=history,observation=observation,checks=checks,issues={CRITERIA[k]:v for k,v in issues.items()},evidence=evidence,source_record=r,source_record_sha256=hashlib.sha256(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),source_messages_retained=True,new_text_edits=[],observed_model_stop=None,observed_model_stop_reason='source dialogue has no actual generation receipt; complete textual turns only',formal_training_ready=False,deployment=False))
    directory=OUT/'receipts';directory.mkdir(exist_ok=True)
    with (directory/(batch+'.jsonl')).open('x',encoding='utf8') as stream:
        for r in records:stream.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    print(json.dumps(dict(batch=batch,actual_fulltext_reviewed=len(records),decisions={d:sum(r['decision']==d for r in records) for d in ['accept','revise','quarantine']},not_a_model_eval=True),ensure_ascii=False))
