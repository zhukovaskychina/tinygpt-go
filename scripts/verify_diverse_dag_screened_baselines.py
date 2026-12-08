"""Rebuild strict matched comparisons on the original and the name-screened open DAG views."""
from collections import defaultdict
import argparse
from pathlib import Path
from statistics import fmean

from audit_triad_visit_rename import records,must
from audit_visit_rename_stream import s0,save
from prepare_diverse_dag_screened_open import OUT as SCREENED
from prepare_diverse_dag_twohop import DEST
from score_diverse_dag_cpu import summarize

OLD=s0.OUT/'diverse-dag-open-before-training-cpu-20261202-v1'
NEW=s0.OUT/'diverse-dag-screened-open-before-training-cpu-20261202-v1'


def run(extra=None, meta=None, tag=None):
    old=s0.read(OLD/'verified-native-results.json');mf=s0.read(SCREENED/'manifest.json')
    must(s0.sha(OLD/'verified-native-results.json')=='42e93c0193701038945bf7002b33dbdd79b3c6a864064a94aa1224ff34b05c1d' and
         old['dev_sha256']==s0.sha(DEST/'dev.jsonl')==mf['paired_source_sha256'],'incorrect original comparison')
    cases=list(records(SCREENED/'dev.jsonl'));previous=list(records(DEST/'dev.jsonl'))
    local=set(s0.read(s0.OUT/'diverse-dag-inventory-20261202-v1/local-overlap.json')['dev_family_ids_with_neighborhood_seen'])
    original_cohorts=s0.read(s0.OUT/'diverse-dag-visits-training-input-20261202-v1/replay-name-exposure.json')['scenes']
    results={};last=''
    models={name:(OLD/name,NEW/name,info) for name,info in old['models'].items()}
    if extra:
        ck=s0.read(meta);orig=extra/'original';later=extra/'screened'
        summ=s0.read(orig/'summary.json');native=s0.read(orig/'inputs.json')
        must(native['source_sha256']==old['dev_sha256'] and native['model_sha256']==ck['checkpoint_sha256'] and
             native['manifest_sha256']==s0.sha(DEST/'manifest.json') and native['device']=='cpu' and native['nice']==12 and
             native['threads']==4 and native['CUDA_VISIBLE_DEVICES']=='' and native['greedy_tokens']==32 and native['batch']==12 and
             summ['finished_at']<=s0.read(later/'summary.json')['started_at'],'additional checkpoint original protocol differs')
        models={tag:(orig,later,{**summ,'model_sha256':native['model_sha256']})}
    for tag,(prior,root,base) in models.items():
        new_sum=s0.read(root/'summary.json');inputs=s0.read(root/'inputs.json')
        before=list(records(prior/'raw.jsonl'));after=list(records(root/'raw.jsonl'))
        must(inputs['source_sha256']==s0.sha(SCREENED/'dev.jsonl')==mf['files']['dev.jsonl'] and
             inputs['model_sha256']==base['model_sha256'] and inputs['manifest_sha256']==s0.sha(SCREENED/'manifest.json') and
             inputs['nice']==12 and inputs['threads']==4 and inputs['device']=='cpu' and inputs['CUDA_VISIBLE_DEVICES']=='' and
             inputs['greedy_tokens']==32 and inputs['batch']==12 and new_sum['started_at']>=last,'wrong paired protocol')
        last=new_sum['finished_at'];same=[]
        must(len(cases)==648 and len({q['id'] for q in cases})==648,'incomplete cases')
        for a,b,s,t in zip(before,after,previous,cases,strict=True):
            must(all(a[k]==b[k]==s[k]==t[k] for k in ('id','answer','scene','world','representation','cell')) and
                 a['question']==s['question']!=t['question']==b['question'] and a['gold_ids']==b['gold_ids'] and
                 b['correct']==(b['output_ids']==b['gold_ids'][:-2] and b['finish_reason'] in ('eos','newline')),'paired prompt/target or strict match differs')
            same.append((a,b))
        must(s0.sha(root/'raw.jsonl')==new_sum['raw_sha256'] and s0.sha(prior/'raw.jsonl')==base['raw_sha256'] and
             summarize(after)==new_sum['panels'] and summarize(before)==base['panels'],'changed raw or unrepeatable aggregate')
        strata=defaultdict(list)
        for a,b in same:
            for k in ('all','local/'+('seen' if a['family'] in local else 'new'),'unknown/'+a['layout'],'family/'+str(a['family']),
                      'original-names/'+('unexposed-in-planned-streams' if original_cohorts[a['scene']]['all_planned_inputs_clean'] else 'exposed')):
                strata[k].append((a,b))
        pair_sums={}
        for k,rs in strata.items():
            p=[a for a,b in rs];q=[b for a,b in rs]
            u=summarize(p)['all'];v=summarize(q)['all']
            by_query=defaultdict(list);by_scene=defaultdict(list)
            for a,b in rs:
                both=a['correct'] and b['correct']
                by_query[a['scene'],a['representation'],a['cell']].append(both);by_scene[a['scene']].append(both)
            must(all(len(g)==3 for g in by_query.values()) and all(len(g)==12 for g in by_scene.values()),'incomplete matched-world groups')
            d=dict(identical_generated_tokens_and_stop=sum(a['output_ids']==b['output_ids'] and a['finish_reason']==b['finish_reason'] for a,b in rs),
                   both_strict=sum(a['correct'] and b['correct'] for a,b in rs),lost=sum(a['correct'] and not b['correct'] for a,b in rs),
                   gained=sum(not a['correct'] and b['correct'] for a,b in rs),n=len(rs),mean_paired_conditional_ce_delta=fmean(
                       b['three_class_ce']-a['three_class_ce'] for a,b in rs),
                   both_names_same_query_all3=sum(all(g) for g in by_query.values()),paired_query_groups=len(by_query),
                   both_names_entire_scene=sum(all(g) for g in by_scene.values()),paired_scenes=len(by_scene))
            pair_sums[k]={'old':u,'screened':v,'paired':d}
        results[tag]={'model_sha256':base['model_sha256'],'old_raw_sha256':base['raw_sha256'],'new_raw_sha256':new_sum['raw_sha256'],
            'new_summary_sha256':s0.sha(root/'summary.json'),'started_at':new_sum['started_at'],'finished_at':new_sum['finished_at'],
            'panels':pair_sums}
    p=(extra or NEW)/'paired-native-verification.json'
    save(p,dict(dataset_sha256=s0.sha(SCREENED/'dev.jsonl'),mapping_sha256=s0.sha(SCREENED/'mappings.json'),
                original_dataset_sha256=old['dev_sha256'],screened_protocol_sha256=s0.sha(NEW/'packet.tar.xz'),
                original_protocol_sha256=s0.sha(OLD/'packet.tar.xz'),checked_new_raw_rows=648*len(results),
                extra_checkpoint_metadata_sha256=s0.sha(meta) if meta else None,
                models=results,verification_script_sha256=s0.sha(Path(__file__))))
    print(s0.sha(p))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--extra',type=Path)
    ap.add_argument('--meta',type=Path);ap.add_argument('--tag');args=ap.parse_args()
    must(bool(args.extra)==bool(args.meta)==bool(args.tag),'additional model requires output folder, metadata and tag')
    run(args.extra,args.meta,args.tag)
