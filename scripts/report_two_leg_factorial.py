"""Verify the completed four-cell predictions against their frozen rows and the original 6000-step panels."""
from collections import Counter
import json
from pathlib import Path

from audit_visit_rename_stream import s0,save
from freeze_two_leg_factorial import OUT,FIXED,MODEL
from score_two_leg_factorial import summarize,must,STATES


def check():
    directory=OUT/'results';inputs=s0.read(directory/'inputs.json');end=s0.read(directory/'summary.json');plan=s0.read(OUT/'inputs-freeze.json')
    must(inputs['model_sha256']==plan['model_sha256']==MODEL and inputs['cases_sha256']==s0.sha(OUT/'cases.jsonl') and
         inputs['device']=='cpu' and inputs['threads']==4 and inputs['nice']==12 and inputs['CUDA_VISIBLE_DEVICES']=='','wrong CPU lock')
    must(end['raw_sha256']==s0.sha(directory/'raw.jsonl') and end['rows']==1920,'bad stored scores')
    want=[json.loads(b) for b in (OUT/'cases.jsonl').read_bytes().splitlines()]
    got=[json.loads(b) for b in (directory/'raw.jsonl').read_bytes().splitlines()]
    oldp=FIXED/'evaluations/step-6000/small-fit/attempt-1/raw.jsonl'
    old={r['id']:r for r in map(json.loads,oldp.read_bytes().splitlines())}
    cross=Counter();delta=0.0
    for r,e in zip(got,want,strict=True):
        must(all(e[k]==r[k] for k in ('id','condition','question','answer','representation','source_proof_slots_0based','base_positive_source_id',
             'actual_exact_presentations','actual_exact_dialog_presentations','actual_equal_named_semantics_in_triad')),'scored rows no longer align')
        must(r['correct']==(r['output_ids']==r['gold_ids'][:-2] and r['finish_reason'] in ('eos','newline')) and
             r['gold_ids'][-2:]==[2,1] and e['messages'][1]['content']=='答案：'+r['answer']+'。','strict token decision differs')
        if r['condition']=='unchanged' and e['base_positive_source_id'] in old:
            b=old[e['base_positive_source_id']];must(b['question']==r['question'] and b['answer']==r['answer'],'native originals differ')
            key=r['subset'];cross[key+'/rows']+=1
            cross[key+'/identical_tokens_stop']+=b['output_ids']==r['output_ids'] and b['finish_reason']==r['finish_reason']
            cross[key+'/same_strict']+=b['correct']==r['correct']
            delta=max(delta,abs(b['three_class_ce']-r['three_class_ce']))
    scores=summarize(got)
    must(scores==end['panels'],'scores do not reproduce')
    total_seen=sum(bool(r['actual_exact_presentations']) for r in got)
    prior=s0.read(OUT/'older-source-membership.json')
    must(prior['cases_sha256']==plan['cases_sha256'] and prior['matched']==0 and total_seen==320,'unexpected exposure')
    verification={'model_sha256':MODEL,'raw_sha256':end['raw_sha256'],'summary_sha256':s0.sha(directory/'summary.json'),
        'selection_sha256':s0.sha(OUT/'inputs-freeze.json'),'source_panel_model_crosscheck':dict(cross),'maximum_old_CE_abs_delta':delta,
        'older_full_training_files':len(prior['sources']),'older_file_rows':sum(s['total_rows'] for s in prior['sources'].values()),
        'older_full_membership_sha256':s0.sha(OUT/'older-source-membership.json'),'all_reproduced':True,'terminal':end['finished_at']}
    target=OUT/'verified.json';save(target,verification)
    return end,verification


if __name__=='__main__':
    result,verified=check()
    print(verified,flush=True)
