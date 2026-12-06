"""Add source-grounded reading cards, preserving existing frozen four-skill inputs."""
from collections import Counter
import hashlib,json,random
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parents[1]
def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    source=REPO/'data/balanced-writing-v1/current-writing-mechanical-admission-ledger-v2/rows.current-candidates.actual.jsonl'
    source_sha=sha(source)
    all_rows=[json.loads(x) for x in source.read_text(encoding='utf-8').splitlines()]
    excluded={r['parent_document_id'] for r in all_rows if any(w in str(r.get('split','')).lower() for w in ('dev','test','sealed','holdout','isolated'))}
    rng=random.Random(20261204);rng.shuffle(all_rows)
    selected=[];seen=set();grades=Counter();seen_bodies=set()
    for r in all_rows:
        grade=r.get('grade');parent=r['parent_document_id'];body=r['messages'][-1]['content']
        if grade not in range(1,7) or grades[grade]>=100 or parent in seen or parent in excluded or not 90<=len(body)<=600:continue
        digest=hashlib.sha256(body.encode()).hexdigest()
        if digest in seen_bodies or any(t in body for t in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')):continue
        kinds=[('literal','sequence'),('cause','summary'),('time','insufficient')][len(selected)%3]
        selected.append({'id':f'g2-reading-{len(selected):05d}','capability':'reading','grade':grade,'passage':body,'target_kinds':kinds,'parent_document_id':parent,'source_body_sha256':digest,'source_ledger_sha256':source_sha,'source_reference':r['source'],'source_split':r.get('split'),'source_quality':'existing mechanically admitted essay; no new content certification','same_source_parent_split_required':True})
        seen.add(parent);seen_bodies.add(digest);grades[grade]+=1
    if grades!=Counter({g:100 for g in range(1,7)}):raise ValueError('insufficient source coverage: '+str(grades))
    path=ROOT/'inputs/reading.jsonl'
    with path.open('x',encoding='utf-8') as f:
        for row in selected:f.write(dumps(row)+'\n')
    manifest=json.loads((ROOT/'input-manifest.original-four-skills.json').read_text(encoding='utf-8'))
    manifest.update(schema='gpu2-five-skills-frozen-inputs-v1',teacher='Qwen/Qwen3.5-9B; verify complete existing snapshot SHA before load',reading={'documents':600,'requested_QA':1200,'grade_counts':dict(grades),'source_ledger':str(source),'source_ledger_sha256':sha(source),'source_reuse_is_not_new_original_essays':True,'same_parent_grouping_required':True,'excluded_opened_dev_test_parent_count':len(excluded)})
    manifest['files']['reading.jsonl']={'rows':600,'sha256':sha(path)}
    with (ROOT/'input-manifest.json').open('x',encoding='utf-8') as f:f.write(dumps(manifest)+'\n')
    print(dumps(manifest))
if __name__=='__main__':main()
