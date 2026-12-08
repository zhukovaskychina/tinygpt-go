"""Compare two actually-trained endpoints at matched dose on both frozen names, preserving complete graph groups."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean

from audit_triad_visit_rename import records,must
from audit_visit_rename_stream import s0,save
from score_diverse_dag_cpu import summarize


def compare(first_meta, second_meta, paths, perturbation, target):
    a=s0.read(first_meta); b=s0.read(second_meta)
    common=('steps_done','batch','init_sha256','teacher_sha256','teacher_total_tokens','source_rows_consumed','old_cap_consumed','first_token_counts')
    must(all(a[k]==b[k] for k in common) and all(a['settings'][k]==b['settings'][k] for k in ('lr','seed','teacher_strength','graph_first_weight')),
         'comparison does not match training dose, initial student, teachers or old replay')
    logical=[m.get('logical_draw_hashes',m['draw_hashes']) for m in (a,b)]
    must(logical[0]==logical[1] and all(a['draw_hashes'][k]==b['draw_hashes'][k] for k in ('old','teachers')),
         'logical draw or teacher stream differs')
    delta={k for k in a['source_rows_sha256'] if a['source_rows_sha256'][k]!=b['source_rows_sha256'][k]}
    if perturbation=='visit-renaming':
        must(delta=={'triad'} and a['draw_hashes']['graph']!=b['draw_hashes']['graph'],'graph data do not match stated intervention')
    else:
        must(not delta and a['draw_hashes']==b['draw_hashes'] and b['applied_premises']['rows']==4*b['steps_done'] and
             b['applied_premises']['weight']==.25,'premise arm differs beyond authorised changes')
    result={}
    for view,(old,new) in paths.items():
        xx=list(records(old/'raw.jsonl'));yy=list(records(new/'raw.jsonl'))
        for p,m,rs in ((old,a,xx),(new,b,yy)):
            must(s0.read(p/'inputs.json')['model_sha256']==m['checkpoint_sha256'] and s0.sha(p/'raw.jsonl')==s0.read(p/'summary.json')['raw_sha256']
                 and summarize(rs)==s0.read(p/'summary.json')['panels'],'mismatched model, raw or aggregate')
        must(len(xx)==648 and all((r['id'],r['question'],r['gold_ids'])==(s['id'],s['question'],s['gold_ids']) for r,s in zip(xx,yy,strict=True)),'cases do not pair')
        bins=defaultdict(list)
        for r,s in zip(xx,yy):
            for key in ('all','unknown/'+r['layout'],'family/'+str(r['family'])):bins[key].append((r,s))
        summaries={}
        for key,rows in bins.items():
            u,v=zip(*rows)
            summaries[key]={'control':summarize(u)['all'],'intervention':summarize(v)['all'],
                 'correct_gained':sum(y['correct'] and not x['correct'] for x,y in rows),
                 'correct_lost':sum(x['correct'] and not y['correct'] for x,y in rows),
                 'same_generated_tokens_and_stop':sum((x['output_ids'],x['finish_reason'])==(y['output_ids'],y['finish_reason']) for x,y in rows),
                 'mean_delta_three_class_ce':fmean(y['three_class_ce']-x['three_class_ce'] for x,y in rows)}
        result[view]={'control_raw_sha256':s0.sha(old/'raw.jsonl'),'intervention_raw_sha256':s0.sha(new/'raw.jsonl'),'groups':summaries}
    save(target,dict(perturbation=perturbation,dose={k:a[k] for k in common},logical_draw_hashes=logical[0],metadata_sha256=[s0.sha(first_meta),s0.sha(second_meta)],
         model_sha256=[a['checkpoint_sha256'],b['checkpoint_sha256']],changed_primary_sources=sorted(delta),views=result))
    print(s0.sha(target))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('control-meta','intervention-meta','old-control','old-intervention','new-control','new-intervention','out'):
        parser.add_argument('--'+arg,required=True,type=Path)
    parser.add_argument('--factor',choices=('visit-renaming','native-premises'),required=True);args=parser.parse_args()
    compare(args.control_meta,args.intervention_meta,{'original':(args.old_control,args.old_intervention),
        'screened':(args.new_control,args.new_intervention)},args.factor,args.out)
