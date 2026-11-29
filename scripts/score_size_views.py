"""Complete-file view/cohort scoring; never repairs model outputs."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import score_counterfactual as kernel

MANIFEST='32ee75658cc52013a899cd47765db813efe19ebd498a2035168308e431f6e5f3'
KERNEL='945dbe41efa64b5f63964b407c0fdf61da2ede29e5f12260f3e6b672317671cd'


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def bind_source(source,manifest_path,report):
    if digest(manifest_path)!=MANIFEST:raise ValueError('frozen surface manifest required')
    manifest=json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    relative=source.resolve().relative_to(manifest_path.parent.resolve()).as_posix();entry=manifest['files'].get(relative)
    if not entry or entry.get('task')!='size' or entry.get('split') not in ('train','dev') or entry.get('format')!='direct':raise ValueError('declared size train/dev direct source required; holdout disabled')
    actual=digest(source);inputs=report.get('sha256',{});model_hash=inputs.get(report.get('model'))
    if actual!=entry['sha256'] or inputs.get(report.get('cases'))!=actual or Path(report.get('cases','')).resolve()!=source.resolve() or report.get('answer_format')!='direct':raise ValueError('source bytes/path/protocol mismatch')
    expected={actual,manifest['files']['size/train.direct.jsonl']['sha256'],manifest['files']['persona.json']['sha256'],model_hash}
    if not isinstance(model_hash,str) or len(model_hash)!=64 or set(inputs.values())!=expected:raise ValueError('input digest set differs from view-training/cases/model/persona')
    rows=[json.loads(line) for line in source.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    n=720 if entry['split']=='train' else 24
    if len(rows)!=n or entry['rows']!=n or len({r['id'] for r in rows})!=n or len({r['question'] for r in rows})!=n or collections.Counter(r['answer'] for r in rows)!=dict.fromkeys(('是','否','无法确定'),n//3):raise ValueError('complete source/view labels required')
    if any(r['task']!='size' or r['split']!=entry['split'] or r['answer_format']!='direct' or r['curriculum_step']!=1 for r in rows):raise ValueError('source task/fold/protocol differs')
    for field,key in (('counterfactual_group','counterfactual_group_counts'),('group','connected_group_counts')):
        if dict(collections.Counter(r[field] for r in rows))!=entry[key]:raise ValueError('group distribution differs')
    if sorted({r['parent_id'] for r in rows})!=entry['parent_ids']:raise ValueError('parent IDs differ')
    logical=collections.Counter(r.get('source_logical_id',r['id']) for r in rows)
    if dict(logical)!=entry['logical_id_counts'] or len(logical)!=entry['logical_questions'] or set(logical.values())!={entry['surface_views_per_logical']}:raise ValueError('incomplete logical surface family')
    for fields,count,size in ((('counterfactual_group','query_subject','query_object','question_negated'),entry['query_groups'],entry['query_cohort_rows']),(('counterfactual_group','semantic_scene'),entry['world_groups'],entry['world_cohort_rows'])):
        counts=collections.Counter(tuple(r[k] for k in fields) for r in rows)
        if len(counts)!=count or set(counts.values())!={size}:raise ValueError('incomplete query/world views')
    return rows,entry,manifest


def summarize(rows,report):
    score=kernel.summarize(rows,report,size_three_way=True)
    results={r['case']['id']:r for r in report['results']};cohorts=collections.defaultdict(list)
    for row in rows:cohorts[row.get('source_logical_id',row['id'])].append(results[row['id']]['correct'])
    score['logical_questions_all_views_correct']=[sum(all(v) for v in cohorts.values()),len(cohorts)]
    return score


def main():
    parser=argparse.ArgumentParser()
    for key in ('manifest','cases','report','out'):parser.add_argument('--'+key,required=True,type=Path)
    parser.add_argument('--task',choices=('size',),required=True);args=parser.parse_args()
    if args.out.exists():raise ValueError('preserve existing score')
    if digest(Path(kernel.__file__))!=KERNEL:raise ValueError('frozen scoring core changed')
    report=json.loads(args.report.read_text(encoding='utf-8-sig'));rows,entry,_=bind_source(args.cases,args.manifest,report)
    if report.get('random_baseline') is not False or report['sha256'].get(report['model'])!=digest(Path(report['model'])):raise ValueError('actual model hash/mode differs')
    config=dict(vocab_size=649,context=4096,dim=64,heads=4,layers=3,fused=True)
    if any(report.get('config',{}).get(k)!=v for k,v in config.items()) or report['config'].get('alibi',False):raise ValueError('architecture differs')
    score=summarize(rows,report)
    score.update(task='size',split=entry['split'],expected_rows=entry['rows'],logical_questions=entry['logical_questions'],views_per_logical=entry['surface_views_per_logical'],
        cases=str(args.cases),cases_sha256=digest(args.cases),predictions=str(args.report),predictions_sha256=digest(args.report),
        model=report['model'],model_sha256=digest(Path(report['model'])),manifest=str(args.manifest),manifest_sha256=digest(args.manifest),
        script_sha256=digest(Path(__file__)),kernel_sha256=KERNEL,canonical_output_inventory=['是','否','无法确定'],
        scope='finite surface views of old single-edge logical cases, internal development only; view rows are not independent logical questions')
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(score,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(score,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
