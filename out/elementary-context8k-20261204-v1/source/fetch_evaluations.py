import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'out/elementary-gpu3-training-20261204-v1/source'))
from gpu3_io import connect,run
R='/root/autodl-tmp/elementary-context8k-20261204-v1';c=connect()
try:
    files=['six/raw.jsonl','six/summary.json','tools/meta.json','tools/episodes.raw.jsonl','answer-ce-groups/summary.json','answer-ce-groups/groups.raw.jsonl','answer-ce-groups/answer-ce.raw.jsonl','oracles/cases.jsonl','oracles/summary.json','review-required.json']
    with c.open_sftp() as s:
        for name in files:
            relative='post-eval-v1/'+name;local=ROOT/relative;local.parent.mkdir(parents=True,exist_ok=True);s.get(R+'/'+relative,str(local),max_concurrent_prefetch_requests=32)
    report=json.loads((ROOT/'post-eval-v1/six/summary.json').read_text());tools=json.loads((ROOT/'post-eval-v1/tools/meta.json').read_text());oracle=json.loads((ROOT/'post-eval-v1/oracles/summary.json').read_text())
    print(json.dumps({'raw_six':{k:{x:v.get(x) for x in ['rows','gate_score','legacy_diagnostic_score','length_cap_rows']} for k,v in report['six'].items()},'tools_full_chain':tools['strict_counts'].get('full_chain'),'tools_alternate_candidates':tools['alternative_review_candidates'],'oracle':oracle},ensure_ascii=False,indent=2))
finally:c.close()
