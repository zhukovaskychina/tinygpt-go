"""Supplement frozen rule v2 with fine-grained evidence eligibility.

Does not change data, manifest, the historical validator or its old report.
All model serving/training code remains outside this offline audit.
"""
import argparse
import collections
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

from validate_rule_expansion import text_reasoning


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda:handle.read(1048576),b''):h.update(block)
    return h.hexdigest()


def inspect(row):
    prompt=row['messages'][0]['content']
    derived=text_reasoning(prompt)
    edges=derived['edges'];a,b=derived['query'];label=derived['value']
    if row['answer']!=label or row['messages'][-1]['content'].split('答案：')[-1]!=label:
        raise ValueError('actual answer disagrees with closure')
    structure=derived['structure']
    outdegree=collections.Counter(x for x,y in edges);indegree=collections.Counter(y for x,y in edges)
    if structure['components']>1:family='disconnected'
    elif structure['facts']==4 and structure['entities']==4:family='diamond'
    elif max(outdegree.values())>=2 and max(indegree.values())<2:family='branch'
    else:family='path'
    if row['category']!='size-'+family:raise ValueError('declared family differs from actual directed topology')
    def one(edge):
        return '是' if edge==(a,b) else '否' if edge==(b,a) else '无法确定'
    missing=structure['query_seen']<2
    predictions={'constant_yes':'是','constant_no':'否','constant_unknown':'无法确定',
                 'first_fact_else_unknown':one(edges[0]),'last_fact_else_unknown':one(edges[-1]),
                 'missing_query_else_yes':'无法确定' if missing else '是',
                 'missing_query_else_no':'无法确定' if missing else '否',
                 'first_mention_order':'无法确定' if missing else ('是' if prompt.find(a)<prompt.find(b) else '否')}
    return family,structure['facts'],structure['mode'],label,predictions


def run(root,out):
    if out.exists():raise FileExistsError(out)
    manifest_path=root/'manifest.json';manifest=json.loads(manifest_path.read_text(encoding='utf8'))
    report={'schema':'rule-granular-shortcut-audit-v1','created_at':datetime.now().astimezone().isoformat(),
        'frozen_root':str(root.resolve()),'frozen_manifest_sha256':sha(manifest_path),
        'historical_validation_sha256':sha(root/'validation.json'),
        'historical_validation_qualification':"Historical validation.json rule_evidence_ready=true was based on shape and fact-count marginals. It is insufficient and superseded for evidence eligibility by this report. The frozen files are unchanged.",
        'audit_script_sha256':sha(Path(__file__)),'binding_files':{},'cells':{},'mode_cells':{},
        'heuristic_policy':'Fixed finite predeclared baselines, not exhaustive shortcut discovery; graph closure/connected-component solvers are the target offline algorithm rather than claimed model evidence.',
        'training_executed':False,'training_ready':False,'deployment':False,
        'whole_inventory_rule_evidence_ready':False,
        'basic_training_data_policy':'Retain valid two-fact tasks as foundational relation reading/information-insufficiency data. Do not remove or alter samples merely to improve aggregate audit scores.',
        'evidence_policy':'Every two-fact cell is excluded from rule-generalization evidence. Three/four-fact cells are eligible only when this actual split/family/fact-count cell and every present format subcell have no listed baseline above 0.5; eligibility is data screening, not a learned-model capability result.'}
    aggregate=collections.defaultdict(collections.Counter);mode_aggregate=collections.defaultdict(collections.Counter)
    label_counts=collections.defaultdict(collections.Counter)
    eligible_rows=collections.Counter();excluded_rows=collections.Counter()
    for name,info in sorted(manifest['files'].items()):
        if not name.startswith('reasoning.'):continue
        path=root/name;actual_sha=sha(path)
        if actual_sha!=info['sha256']:raise ValueError('frozen SHA mismatch '+name)
        report['binding_files'][name]={'sha256':actual_sha,'expected_rows':info['rows']}
        n=0
        for line in path.open(encoding='utf8'):
            row=json.loads(line);family,facts,mode,label,preds=inspect(row);n+=1
            key=f"{row['split']}|{family}|facts={facts}"
            modekey=key+'|format='+mode
            label_counts[key][label]+=1
            for target in (aggregate[key],mode_aggregate[modekey]):
                target['rows']+=1
                for heuristic,pred in preds.items():target[heuristic]+=pred==label
            if n%100000==0:print(f'audited={name}:{n}',flush=True)
        if n!=info['rows']:raise ValueError('row-count mismatch '+name)
    def finish(key,counter):
        n=counter['rows'];rates={k:v/n for k,v in counter.items() if k!='rows'}
        failures={k:v for k,v in rates.items() if v>0.5}
        facts=int(re.search(r'facts=(\d+)',key)[1])
        return {'rows':n,'accuracies':rates,'over_50_percent':failures,
                'exclude_from_rule_generalization_evidence':facts==2 or bool(failures),
                'role':'foundational_only' if facts==2 else 'listed_shortcuts_failed' if failures else 'candidate_rule_evidence_cell'}
    for key,counter in sorted(mode_aggregate.items()):report['mode_cells'][key]=finish(key,counter)
    for key,counter in sorted(aggregate.items()):
        cell=finish(key,counter);cell['labels']=dict(label_counts[key])
        bad_modes=[k for k,v in report['mode_cells'].items() if k.startswith(key+'|') and v['over_50_percent']]
        cell['format_subcell_failures']=bad_modes
        if bad_modes:cell['exclude_from_rule_generalization_evidence']=True
        report['cells'][key]=cell
        split=key.split('|')[0]
        (excluded_rows if cell['exclude_from_rule_generalization_evidence'] else eligible_rows)[split]+=cell['rows']
    report['candidate_rule_evidence_rows_by_split']=dict(eligible_rows)
    report['foundational_or_failed_rows_by_split']=dict(excluded_rows)
    report['three_four_fact_failures']={k:v for k,v in report['cells'].items() if 'facts=2' not in k and v['exclude_from_rule_generalization_evidence']}
    out.mkdir(parents=True)
    (out/'granular-shortcut-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'whole_inventory_rule_evidence_ready':False,'candidate_evidence_rows':dict(eligible_rows),
                      'excluded_foundational_or_failed_rows':dict(excluded_rows),'three_four_fact_failures':list(report['three_four_fact_failures'])},ensure_ascii=False),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();run(args.root,args.out)
