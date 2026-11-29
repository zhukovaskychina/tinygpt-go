"""Complete-file strict scoring for metadata-only semantic cohort balance."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import score_counterfactual as kernel

MANIFEST='818ef15e862ed48244de338e48fca2beb64e203a963a2ae03df8cb5ae512c414'
KERNEL='945dbe41efa64b5f63964b407c0fdf61da2ede29e5f12260f3e6b672317671cd'
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def bind_source(source,manifest_path,report,task):
    if task not in ('size','information') or digest(manifest_path)!=MANIFEST:raise ValueError('explicit task and frozen manifest required')
    manifest=json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    relative=source.resolve().relative_to(manifest_path.parent.resolve()).as_posix();entry=manifest['files'].get(relative)
    if not entry or entry.get('task')!=task or entry.get('split') not in ('train','dev') or entry.get('format')!='direct':raise ValueError('only declared train/dev/aux allowed, holdout disabled')
    actual=digest(source);inputs=report.get('sha256',{});model_hash=inputs.get(report.get('model'))
    if actual!=entry['sha256'] or inputs.get(report.get('cases'))!=actual or Path(report.get('cases','')).resolve()!=source.resolve() or report.get('answer_format')!='direct':raise ValueError('source hash/path/protocol mismatch')
    expected={actual,manifest['files'][f'{task}/train.direct.jsonl']['sha256'],manifest['files']['persona.json']['sha256'],model_hash}
    if not isinstance(model_hash,str) or len(model_hash)!=64 or set(inputs.values())!=expected:raise ValueError('complete input digest set mismatch')
    rows=[json.loads(s) for s in source.read_text(encoding='utf-8-sig').splitlines() if s.strip()]
    if len(rows)!=entry['rows'] or len({r['id'] for r in rows})!=len(rows) or len({r['question'] for r in rows})!=len(rows):raise ValueError('incomplete or duplicate source')
    if any(r['task']!=task or r['split']!=entry['split'] or r['answer_format']!='direct' or r['curriculum_step']!=1 for r in rows):raise ValueError('task/fold/protocol changed')
    for field,key in (('answer','class_counts'),('category','category_counts'),('counterfactual_group','counterfactual_group_counts'),('group','connected_group_counts')):
        if dict(collections.Counter(r[field] for r in rows))!=entry[key]:raise ValueError('source distribution differs: '+field)
    for fields,key in ((('counterfactual_group','query_subject','query_object','question_negated'),'query_counts'),(('counterfactual_group','semantic_scene'),'world_counts')):
        counts=collections.Counter(json.dumps([r[k] for k in fields],ensure_ascii=False,sort_keys=True,separators=(',',':')) for r in rows)
        if dict(counts)!=entry[key]:raise ValueError('cohort geometry mismatch')
    return rows,entry,manifest

def summarize(rows,report):
    score=kernel.summarize(rows,report,size_three_way=True)
    counts=collections.Counter(r['answer'] for r in rows)
    recall={gold:score['confusion'].get(gold,{}).get(gold,0)/n for gold,n in counts.items()}
    # Auxiliary all-unknown probe declares its one observed class; never a three-class pass.
    score.update(class_recall=recall,minimum_class_recall=min(recall.values()),macro_recall=sum(recall.values())/len(recall),
        observed_classes=sorted(counts),raw_majority_baseline=max(counts.values())/len(rows))
    results={r['case']['id']:r['correct'] for r in report['results']}
    slices=collections.defaultdict(list)
    for row in rows:slices[row.get('contrast_kind','original-regression')].append(results[row['id']])
    score['contrast_slices']={k:[sum(v),len(v)] for k,v in slices.items()}
    rates=[sum(v)/len(v) for v in slices.values()]
    score['minimum_semantic_cohort_accuracy']=min(rates)
    score['macro_semantic_cohort_accuracy']=sum(rates)/len(rates)
    if rows[0]['task']=='information':
        pairs=collections.defaultdict(list)
        for row in rows:pairs[row['semantic_scene'],row['query_subject'],row['query_object']].append(row)
        if any(len(v)!=2 or {r['question_negated'] for r in v}!={False,True} for v in pairs.values()):raise ValueError('complete negation pair geometry required')
        score['negation_pairs_all_correct']=[sum(all(results[r['id']] for r in v) for v in pairs.values()),len(pairs)]
    return score

def main():
    p=argparse.ArgumentParser()
    for key in ('manifest','cases','report','out'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--task',choices=('size','information'),required=True);a=p.parse_args()
    if a.out.exists():raise ValueError('preserve existing score')
    if digest(Path(kernel.__file__))!=KERNEL:raise ValueError('strict scoring kernel changed')
    raw=json.loads(a.report.read_text(encoding='utf-8-sig'));rows,entry,_=bind_source(a.cases,a.manifest,raw,a.task)
    if raw.get('random_baseline') is not False or raw['sha256'].get(raw['model'])!=digest(Path(raw['model'])):raise ValueError('actual model/mode mismatch')
    config=dict(vocab_size=649,context=4096,dim=64,heads=4,layers=3,fused=True)
    if any(raw.get('config',{}).get(k)!=v for k,v in config.items()) or raw['config'].get('alibi',False):raise ValueError('architecture differs')
    score=summarize(rows,raw)
    score.update(task=a.task,split=entry['split'],auxiliary=entry['auxiliary'],expected_rows=entry['rows'],
        model=raw['model'],model_sha256=digest(Path(raw['model'])),cases=str(a.cases),cases_sha256=digest(a.cases),
        manifest_sha256=MANIFEST,predictions=str(a.report),predictions_sha256=digest(a.report),script_sha256=digest(Path(__file__)),kernel_sha256=KERNEL,
        scope='public internal single-fact semantic course; no global blind/general reasoning claim')
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(score,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(score,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
