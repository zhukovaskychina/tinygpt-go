"""Frozen-source direct-answer scoring for the narrow single-fact courses."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import score_counterfactual as kernel

MANIFEST='a4c8d06f3b94523239ee96616d840759642438ee8b392cd641d3ed8e81e68839'
KERNEL='945dbe41efa64b5f63964b407c0fdf61da2ede29e5f12260f3e6b672317671cd'


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def bind_source(source,manifest_path,report,task):
    if task not in ('size','information') or digest(manifest_path)!=MANIFEST:raise ValueError('frozen manifest and explicit task required')
    manifest=json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    relative=source.resolve().relative_to(manifest_path.parent.resolve()).as_posix();entry=manifest['files'].get(relative)
    if not entry or entry.get('task')!=task or entry.get('split') not in ('train','dev') or entry.get('format')!='direct':raise ValueError('declared task train/dev direct source required, holdout disabled')
    actual=digest(source);inputs=report.get('sha256',{});model_hash=inputs.get(report.get('model'))
    if actual!=entry['sha256'] or inputs.get(report.get('cases'))!=actual or Path(report.get('cases','')).resolve()!=source.resolve() or report.get('answer_format')!='direct':raise ValueError('source hash/path/protocol mismatch')
    expected={actual,manifest['files'][f'{task}/train.direct.jsonl']['sha256'],manifest['files']['persona.json']['sha256'],model_hash}
    if not isinstance(model_hash,str) or len(model_hash)!=64 or set(inputs.values())!=expected:raise ValueError('complete input digest set differs from task/cases/model/persona')
    rows=[json.loads(line) for line in source.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    n={'size':{'train':120,'dev':24},'information':{'train':192,'dev':96}}[task][entry['split']]
    if entry['rows']!=n or len(rows)!=n or len({r['id'] for r in rows})!=n or collections.Counter(r['answer'] for r in rows)!=dict.fromkeys(('是','否','无法确定'),n//3):raise ValueError('complete source geometry required')
    if any(r['task']!=task or r['split']!=entry['split'] or r['answer_format']!='direct' or r['curriculum_step']!=1 for r in rows):raise ValueError('source task/fold/protocol changed')
    for field,key in (('counterfactual_group','counterfactual_group_counts'),('group','connected_group_counts')):
        if dict(collections.Counter(r[field] for r in rows))!=entry[key]:raise ValueError('group distribution mismatch')
    if sorted({r['parent_id'] for r in rows})!=entry['parent_ids']:raise ValueError('parent IDs changed')
    for fields,count,size in ((("counterfactual_group","query_subject","query_object","question_negated"),entry['query_groups'],3),(("counterfactual_group","semantic_scene"),entry['world_groups'],2 if task=='size' else 4)):
        counts=collections.Counter(tuple(r[k] for k in fields) for r in rows)
        if len(counts)!=count or set(counts.values())!={size}:raise ValueError('incomplete world/query cohorts')
    return rows,entry,manifest


def summarize(rows,report):
    return kernel.summarize(rows,report,size_three_way=True)


def main():
    parser=argparse.ArgumentParser()
    for key in ('manifest','cases','report','out'):parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--task',choices=('size','information'),required=True);args=parser.parse_args()
    if args.out.exists():raise ValueError('preserve existing score')
    if digest(Path(kernel.__file__))!=KERNEL:raise ValueError('frozen direct scoring kernel changed')
    report=json.loads(args.report.read_text(encoding='utf-8-sig'));rows,entry,_=bind_source(args.cases,args.manifest,report,args.task)
    if report.get('random_baseline') is not False or report['sha256'].get(report['model'])!=digest(Path(report['model'])):raise ValueError('actual model hash/mode mismatch')
    config=dict(vocab_size=649,context=4096,dim=64,heads=4,layers=3,fused=True)
    if any(report.get('config',{}).get(k)!=v for k,v in config.items()) or report['config'].get('alibi',False):raise ValueError('foundation architecture differs')
    score=summarize(rows,report)
    score.update(task=args.task,split=entry['split'],expected_rows=entry['rows'],cases=str(args.cases),cases_sha256=digest(args.cases),
        predictions=str(args.report),predictions_sha256=digest(args.report),model=report['model'],model_sha256=digest(Path(report['model'])),
        manifest=str(args.manifest),manifest_sha256=digest(args.manifest),script_sha256=digest(Path(__file__)),kernel_sha256=KERNEL,
        size_label_inventory=['是','否','无法确定'],scope='single-fact internal development course; not general reasoning or a new global blind test')
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(score,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(score,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
