"""Read existing outputs only: compare with a deliberately shallow OFFLINE rule.

This rule is not part of inference and never supplies answers to the model.
"""
import collections
import hashlib
import json
import re
from pathlib import Path


root=Path('out/reasoning-expansion/babi-v5-symbolic-step1/information-direct-s42')
entries=[]
for report_path in sorted(root.glob('step*.json')):
    if not re.fullmatch(r'step\d{6}\.(train|dev)\.json',report_path.name):continue
    report=json.loads(report_path.read_text(encoding='utf-8-sig'))
    cases=Path(report['cases'])
    source={row['id']:row for row in map(json.loads,cases.read_text(encoding='utf-8-sig').splitlines())}
    counts=collections.Counter();groups=collections.defaultdict(list);polarity_pairs=collections.defaultdict(list)
    by_kind=collections.defaultdict(collections.Counter)
    for result in report['results']:
        row=source[result['case']['id']]
        if row['task']!='information' or row['curriculum_step']!=1:raise ValueError('Only frozen one-constraint information course')
        query=re.search(r'([甲乙丙丁戊己庚辛]兔)(不在|在)([^。？]+)吗？$',row['question'])
        if not query:raise ValueError('Unrecognized query')
        actor=query[1]
        facts=[text[len(actor):] for text in row['facts'] if text.startswith(actor)]
        if len(facts)!=1:raise ValueError('Expected one clause about queried actor')
        clause=facts[0]
        kind='in' if clause.startswith('在') else 'or' if clause.startswith('只能在') else 'not' if clause.startswith('不在') else None
        if kind is None:raise ValueError('Unrecognized clause')
        # Deliberately ignore the location value and the query polarity.
        prediction='否' if kind=='in' else '无法确定'
        correct=prediction==row['answer'];counts['baseline_correct']+=correct;counts['total']+=1
        counts['model_correct']+=result['correct'];counts['agreement']+=prediction==result['predicted']
        opposite='是' if kind=='in' else '无法确定'
        counts['agreement_yes_prototype']+=opposite==result['predicted']
        subset='negative' if row['question_negated'] else 'positive'
        counts[subset+'_total']+=1;counts[subset+'_correct']+=result['correct']
        by_kind[kind]['total']+=1;by_kind[kind]['model_correct']+=result['correct']
        by_kind[kind]['baseline_agreement']+=prediction==result['predicted']
        groups[row['counterfactual_group']].append(correct)
        polarity_pairs[row['counterfactual_group'],row['semantic_scene'],row['query_subject'],row['query_object']].append((row,result))
    if len(report['results'])!=len(source):raise ValueError('Incomplete source coverage')
    if counts['baseline_correct']*3!=counts['total']*2:raise ValueError('Unexpected baseline distribution')
    pairs=collections.Counter()
    for pair in polarity_pairs.values():
        if len(pair)!=2 or {row['question_negated'] for row,result in pair}!={False,True}:raise ValueError('Incomplete polarity pair')
        unknown=all(row['answer']=='无法确定' for row,result in pair)
        kind='unknown' if unknown else 'known'
        pairs[kind+'_pairs']+=1;pairs[kind+'_both_correct']+=all(result['correct'] for row,result in pair)
        if not unknown:pairs['known_valid_yes_no_flip']+={result['predicted'] for row,result in pair}=={'是','否'}
    entries.append(dict(report=str(report_path),report_sha256=hashlib.sha256(report_path.read_bytes()).hexdigest(),
                        cases_sha256=hashlib.sha256(cases.read_bytes()).hexdigest(),counts=dict(counts),
                        polarity_pairs=dict(pairs),
                        by_clause_kind={kind:dict(values) for kind,values in by_kind.items()},
                        baseline_complete_parents=[sum(all(values) for values in groups.values()),len(groups)]))
out=root.parent/'information-shallow-diagnostic.json'
out.write_text(json.dumps(dict(offline_rule_not_model=True,
              rule='queried actor clause is in -> always 否; or/not -> 无法确定; location and question polarity ignored',
              script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),entries=entries),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for entry in entries:
    print(Path(entry['report']).name,entry['counts'])
