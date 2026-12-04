"""Bind reviewed baseline annotations to this exact model and actual outputs.

This is an offline annotation ledger, not a general-purpose semantic scorer.
It refuses different raw generations; candidate outputs require new review.
"""
import collections,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from course_row_contract import sha,canonical,digest
RAW_SHA='d68c6c77d1962c1d74446995a48df228aa26b0a2d424682472a2da379d25746b'
MODEL_SHA='0d2e629ae3574dc5cf91284db1ec61a7eaa20d48407ad77934f0cdcdef15970a'
# Reviewed complete actual user turns and student outputs, including rolling history.
# Minor prefixes/disfluency do not fail semantics; contradictions and filler do.
CHAT_PASS={3,5,7,10,12,14,16,21,22,24,25,26,27,28,30,34,35,37,39,47,61,62,64,67,68,70,71,72,74,77,78,79,80,83,84,85,86,87,88,89,90,93,96,97,99}
REASONING_EXPLANATION_PASS={16,19,52,62,76}
COT_PASS={4,5,9,56,67,71,78}
COT_NOTES={4:'The exact two alternatives are preserved; the statement that information cannot determine the place answers the query without inventing a premise.',5:'The exact alternatives and inability to determine one are preserved; the malformed final-field prefix does not change the meaning.',9:'Correctly cites both allowed places and insufficient evidence; no false location is asserted.',56:'The omitted subject refers to the queried person; the cited known place matches the actual premise and supports yes.',67:'The cited alternatives match the queried person and support uncertainty; the final-field wording variation is accepted.',71:'Correctly cites the two alternatives and explicitly says the information cannot determine which.',78:'The queried subject is implicit; the stated location is exactly its known location and supports yes.'}
REASONING_NOTES={30:'The additional explanation is not intelligible evidence for the correct uncertainty label.',32:'The additional sentence is not a coherent account of the object movement.',53:'The additional sentence does not describe a valid premise or deduction.',55:'The added Shanghai-school claim is unrelated to the question and does not support the conclusion.',57:'The added division claim is not a valid operation on the stated size relation.'}
def main():
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,default=ROOT/'baseline-final');args=ap.parse_args()
    raw=ROOT/'baseline-six-v2/raw.jsonl'
    if sha(raw)!=RAW_SHA:raise ValueError('manual annotations are bound to exact baseline raw output only')
    summary=json.loads((ROOT/'baseline-six-v2/summary.json').read_text())
    if summary['model_sha256']!=MODEL_SHA:raise ValueError('baseline model changed')
    oracle={(r['capability'],r['index']):r for r in map(json.loads,(ROOT/'baseline-oracles/cases.jsonl').read_text(encoding='utf-8').splitlines())}
    rubric=json.loads((ROOT/'evaluation/retention/content-rubric.json').read_text())
    toolmeta=json.loads((ROOT/'baseline-tools-closedloop/meta.json').read_text());toolrows=[json.loads(s) for s in (ROOT/'baseline-tools-closedloop/episodes.raw.jsonl').read_text(encoding='utf-8').splitlines()]
    if toolmeta['rows']!=100 or toolmeta['status']!='finished' or len(toolrows)!=100:raise ValueError('tool loop incomplete')
    ledger=[]
    for row in map(json.loads,raw.read_text(encoding='utf-8').splitlines()):
        cap=row['dataset'];i=row['index'];stop=all(x in ('eos','newline') for x in row['stops']);note='';method=''
        if cap=='math':passed=oracle[cap,i]['score']['content_correct'];method='independent-question-arithmetic';note='Actual question independently recomputed; all ambiguous numeric/comparison outputs resolved and recorded.'
        elif cap=='reasoning':
            result=oracle[cap,i]['score'];passed=bool(result['conclusion_correct'] and (result['direct_answer'] or i in REASONING_EXPLANATION_PASS))
            if i==83:passed=True;note='Semantic variant 无法确定地 is accepted; the trailing particle does not change the uncertainty answer.'
            else:note=REASONING_NOTES.get(i,'Independent closure/open-world/movement oracle; correct direct answers or independently reviewed valid explanations accepted.')
            method='independent-question-world-oracle-and-bound-output-review'
        elif cap=='chat':
            passed=i in CHAT_PASS;method='root-semantic-review-frozen-rubric'
            note='Answers the actual request consistently with the fixed persona; semantic variants and minor disfluency accepted.' if passed else 'Actual output omits the requested information, gives a wrong answer, is incoherent, or fails at least one actual turn. Full request and output are bound below.'
            if i in (81,91):note='Whole multi-turn case fails: later actual response misrepresents the explanation or repeats filler; all turns, not a gold assistant history, were reviewed.'
        elif cap=='essay':
            passed=False;method='root-full-output-and-title-review-frozen-rubric';note='The actual output does not supply a coherent completed composition on the requested title; outputs include unrelated answers, unfinished fragments, invented referents or repeated filler. Length alone was never a pass/fail rule.'
        elif cap=='cot':
            passed=i in COT_PASS;method='independent-premise-oracle-and-root-proof-review'
            note=COT_NOTES.get(i,'A correct label alone is insufficient: actual output has a false/changed premise, missing requested explanation, unsupported or incoherent derivation, repeated filler, or an incorrect conclusion. Source question oracle is recorded separately.')
        else:
            passed=bool(toolrows[i]['metrics']['full_chain']);method='actual-model-closedloop-real-offline-executor';note='No gold tool result or gold assistant continuation was supplied. All model episodes failed before a valid tool call; positive control reference replay is separately 100/100.'
        history=[];turns=[]
        for user,prediction in zip(row['messages'][::2],row['predictions']):
            history.append(user);turns.append({'actual_history':list(history),'actual_output':prediction});history.append({'role':'assistant','content':prediction})
        entry={'capability':cap,'index':i,'case_sha256':digest(row),'source_model_sha256':MODEL_SHA,'content_pass':bool(passed),'strict_pass':bool(passed and stop and not row['contract_violations']),'observed_stops':row['stops'],'method':method,'reviewer':'root assistant; not a separate human or expert certification','review_note':note,'actual_turns':turns}
        if cap=='tools':
            episode=toolrows[i]
            entry.update(case_id=episode['id'],case_sha256=digest(episode),evaluation_input_row_sha256=episode['source_row_sha256'],closedloop_episode=episode,
                         actual_turns=[{'actual_wire_history':a['wire_messages'],'actual_output':a['raw_output']} for a in episode['actions']],
                         observed_stops=[a['stop_reason'] for a in episode['actions']],strict_pass=bool(passed))
        ledger.append(entry)
    out=args.out;out.mkdir()
    (out/'case-ledger.jsonl').write_text(''.join(canonical(r)+'\n' for r in ledger),encoding='utf-8')
    scores={cap:{'rows':100,'scorable_rows':100,'content_correct':sum(r['content_pass'] for r in ledger if r['capability']==cap),'strict_correct':sum(r['strict_pass'] for r in ledger if r['capability']==cap)} for cap in ('math','reasoning','chat','essay','tools','cot')}
    for value in scores.values():value['content_pct']=value['content_correct'];value['strict_pct']=value['strict_correct']
    report={'model_sha256':MODEL_SHA,'raw_sha256':RAW_SHA,'matrix':scores,'measurement_complete':True,'deployment':False,'model_capability_passed':False,'delivery_ready':False,'rubric_sha256':sha(ROOT/'evaluation/retention/content-rubric.json'),'case_ledger_sha256':sha(out/'case-ledger.jsonl'),'scoring_code_sha256':sha(__file__),'group_and_ce':json.loads((ROOT/'baseline-answer-ce-groups/summary.json').read_text()),'teacher_attempt':{'receipts':str(ROOT/'baseline-content-receipts.jsonl'),'protocol_valid_jobs':0,'protocol_invalid_jobs':304,'used_as_student_zero':False,'used_for_final_scores':False,'resolution':'Actual-output root review and independent question oracles replace invalid teacher judgments. This is not a successfully calibrated automatic teacher judge.'},'limitations':['Opened retention, not blind generalization.','Root annotations are specific to this exact baseline output; a new candidate needs review of its own outputs under the same rubric.','Zero baseline in several capabilities is not an absolute delivery threshold. No automatic release is authorized.','Tool benchmark uses real offline executor responses; no live MCP or live web access is established.','Tool operational stop profile is eos-or-newline, matching assistant-turn training supervision. Historical EOS-only source claims are retained as diagnostics; newline is not reported as EOS.']}
    report['tools_raw_sha256']=sha(ROOT/'baseline-tools-closedloop/episodes.raw.jsonl')
    report['matrix_case_sources']={'math_reasoning_chat_essay_cot':'baseline-six-v2/raw.jsonl','tools':'baseline-tools-closedloop/episodes.raw.jsonl'}
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(canonical(scores))
if __name__=='__main__':main()
