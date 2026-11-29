"""Projection of ALREADY STORED free generations; no new model execution."""
import hashlib
import json
import re
from pathlib import Path
from score_counterfactual import summarize


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


source=Path('out/reasoning-expansion/babi-v5-symbolic-step1/information-direct-s42')
data=Path('data/babi-information-positive/v1')
entries=[]
for path in sorted(source.glob('step*.json')):
    match=re.fullmatch(r'step(\d{6})\.(train|dev)\.json',path.name)
    if not match:continue
    step,split=int(match[1]),match[2]
    cases=data/f'curriculum/information-step1.{split}.direct.jsonl'
    rows=[json.loads(line) for line in cases.read_text(encoding='utf-8').splitlines()]
    identities={row['id'] for row in rows}
    original=json.loads(path.read_text(encoding='utf-8-sig'))
    projection=dict(original,results=[result for result in original['results'] if result['case']['id'] in identities])
    score=summarize(rows,projection)
    entries.append(dict(full_course_updates=step,split=split,source_free_generation_report=str(path),
                        source_predictions_sha256=digest(path),positive_cases=str(cases),positive_cases_sha256=digest(cases),
                        model=original['model'],expected_exposure_per_positive_example=step*8/768,metrics=score))
out=source.parent/'information-positive-projection.json'
out.write_text(json.dumps(dict(new_neural_execution=False,
               description='Exact-ID subset of previously stored full V5 free generations; common inputs and targets unchanged. Not a new or independent model test.',
               script_sha256=digest(Path(__file__)),scorer_sha256=digest(Path('scripts/score_counterfactual.py')),entries=entries),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for row in entries:
    if row['split']=='dev':print(row['full_course_updates'],row['metrics']['accuracy'],row['metrics']['same_query_different_facts_all_correct'])
