"""Offline, complete-file paired scoring; never runs a model or selects answers."""
import argparse
import collections
import hashlib
import json
import re
from pathlib import Path


def direct_answer(text):
    match=re.fullmatch(r'答案：([^。.；;：:!?！？,， \t\r\n]+)。?',text)
    return match[1] if match else ''


def summarize(rows,report,size_three_way=False):
    if report.get('answer_format')!='direct':raise ValueError('This paired scorer requires direct protocol')
    classes={'size':('是','否','无法确定') if size_three_way else ('是','否'),'information':('是','否','无法确定')}
    if any(row['task'] not in classes or row['answer'] not in classes[row['task']] for row in rows):
        raise ValueError('Source gold does not match declared size/information label inventory')
    source={row['id']:row for row in rows}
    if len(source)!=len(rows):raise ValueError('Duplicate source ID')
    results={}
    for result in report['results']:
        case=result['case'];identity=case['id']
        if identity not in source or identity in results:raise ValueError('Unknown/duplicate prediction ID')
        row=source[identity]
        if case['question']!=row['question'] or case['answer']!=row['answer']:raise ValueError('Prediction source mismatch')
        parsed=direct_answer(result['generated']) if result['stop_reason']=='stop' else ''
        correct=parsed==row['answer']
        if parsed!=result['predicted'] or correct!=result['correct']:raise ValueError('Strict generated answer disagrees with recorded score')
        results[identity]=dict(correct=correct,predicted=parsed,field_valid=bool(parsed))
    if set(results)!=set(source):raise ValueError('Incomplete predictions; partial cohorts are not scored')
    families={key:collections.defaultdict(list) for key in ('parents','queries','facts','connected','supports')}
    confusion=collections.defaultdict(collections.Counter)
    for identity,row in source.items():
        result=results[identity];parent=row['counterfactual_group']
        query=(row['query_subject'],row['query_object'],row.get('question_negated',False))
        families['parents'][parent].append(result)
        families['queries'][parent,query].append(result)
        families['facts'][parent,row.get('semantic_scene',row.get('fact_scene'))].append(result)
        families['connected'][row['group']].append(result)
        depth=row.get('proof_depth') if row['task']=='size' else row.get('support_fact_count')
        families['supports']['unknown' if depth is None else str(depth)].append(result)
        confusion[row['answer']][result['predicted'] or '<invalid>']+=1
    all_correct=lambda groups:[sum(all(r['correct'] for r in values) for values in groups.values()),len(groups)]
    metric=dict(accuracy=[sum(r['correct'] for r in results.values()),len(rows)],
                valid_fields=sum(r['field_valid'] for r in results.values()),
                valid_class_fields=sum(result['predicted'] in classes[source[identity]['task']] for identity,result in results.items()),
                complete_parent_cohorts=all_correct(families['parents']),
                same_query_different_facts_all_correct=all_correct(families['queries']),
                same_facts_different_queries_all_correct=all_correct(families['facts']),
                connected_source_groups_all_correct=all_correct(families['connected']),
                minimum_support={depth:[sum(r['correct'] for r in values),len(values)] for depth,values in families['supports'].items()},
                confusion={gold:dict(counts) for gold,counts in confusion.items()})
    return metric


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--cases',required=True);parser.add_argument('--report',required=True);parser.add_argument('--out',required=True)
    parser.add_argument('--size-three-way',action='store_true',help='Explicitly declare size labels 是/否/无法确定; default size protocol remains binary')
    args=parser.parse_args();source=Path(args.cases);predictions=Path(args.report);out=Path(args.out)
    if out.exists():raise ValueError('Preserve existing score artifact')
    rows=[json.loads(line) for line in source.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    report=json.loads(predictions.read_text(encoding='utf-8-sig'))
    result=summarize(rows,report,size_three_way=args.size_three_way)
    if args.size_three_way:result['size_label_inventory']=['是','否','无法确定']
    result.update(cases=str(source),cases_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  predictions=str(predictions),predictions_sha256=hashlib.sha256(predictions.read_bytes()).hexdigest(),
                  script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),model=report['model'])
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
