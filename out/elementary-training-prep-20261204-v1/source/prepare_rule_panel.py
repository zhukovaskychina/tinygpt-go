import collections,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from course_row_contract import sha,canonical
from validate_rule_expansion import text_reasoning
source=REPO/'data/rule-expansion-v1/inventory-v2/reasoning.opened-dev.jsonl'
groups=collections.defaultdict(list)
for line in source.open(encoding='utf-8'):
    r=json.loads(line);groups[r['scene_id']].append(r)
selected=[]
for key,rows in sorted(groups.items())[:34]:
    if len(rows)!=3 or {text_reasoning(r['messages'][0]['content'])['value'] for r in rows}!={'是','否','无法确定'}:raise ValueError('complete same-scene triples required')
    selected.extend(rows)
out=ROOT/'evaluation/reasoning.opened-groups102.jsonl'
out.write_text(''.join(canonical(r)+'\n' for r in selected),encoding='utf-8')
report={'source':str(source),'source_sha256':sha(source),'output_sha256':sha(out),'rows':len(selected),'complete_groups':34,'selection':'34 sorted original scene IDs; all three questions retained','scope':'opened development; never called blind','deployment':False}
(ROOT/'evaluation/reasoning.opened-groups102.manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(canonical(report))
