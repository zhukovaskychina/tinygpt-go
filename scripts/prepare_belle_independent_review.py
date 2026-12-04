"""Freeze explicit stratified opened review; no semantic approval or network."""
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re
from datetime import datetime

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data/course-expansion-sources-v1/belle-viewer-snapshot-v1/partial76-initial-scan-v2'
OUT=ROOT/'data/course-expansion-sources-v1/belle-viewer-snapshot-v1/independent150-v1'
SEED=20261203
QUOTAS={(2,False):25,(2,True):25,(3,False):17,(3,True):18,(4,False):12,(4,True):13,(5,False):8,(5,True):8,(6,False):3,(6,True):7,(7,False):3,(7,True):5,(8,True):6}
RUBRIC=['input_complete','addresses_actual_request','content_correct_or_supported','age_appropriate','natural_chinese','history_usage_correct','latest_state_correct','role_identity_correct','no_fake_execution','complete_without_unjustified_repetition','whitespace_derivation_faithful']

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rank(r):return hashlib.sha256((str(SEED)+'/'+r['id']).encode()).hexdigest()
def state(r):return any(re.search(r'我叫|我的名字|我爸爸|我妈妈',m['content']) for m in r['messages'][::2])
def bucket(r):return r['turns'],sum(len(m['content']) for m in r['messages'])>300
def write(path,value):
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')

def main():
    rows=list(map(json.loads,(SOURCE/'dialogue_review.candidate.jsonl').read_text(encoding='utf8').splitlines()));assert len(rows)==2988
    manifest=json.loads((SOURCE/'candidate-manifest.json').read_text(encoding='utf8'));assert manifest['files']['dialogue_review.candidate.jsonl']==sha(SOURCE/'dialogue_review.candidate.jsonl')
    groups=defaultdict(list)
    for r in rows:groups[r['conversation_group']].append(r)
    representatives=[min(rs,key=lambda r:(not state(r),rank(r))) for rs in groups.values()]
    mandatory={r['id'] for r in representatives if state(r) or len(groups[r['conversation_group']])>1};chosen=[]
    for key,n in QUOTAS.items():
        pool=sorted([r for r in representatives if bucket(r)==key],key=lambda r:(r['id'] not in mandatory,rank(r)));assert len(pool)>=n
        chosen+=pool[:n]
    assert len(chosen)==150 and len({r['conversation_group'] for r in chosen})==150 and mandatory<={r['id'] for r in chosen}
    chosen.sort(key=lambda r:(r['turns'],bucket(r)[1],rank(r)))
    allrows=list(map(json.loads,(SOURCE/'candidates.all-scopes.jsonl').read_text(encoding='utf8').splitlines()));supplement=[r for r in allrows if state(r) and r['category']!='dialogue_review'];assert len(supplement)==2
    OUT.mkdir(parents=True,exist_ok=False)
    for name,items in [('inputs.actual150.jsonl',chosen),('user-state-outside-dialogue.supplement2.jsonl',supplement)]:
        with (OUT/name).open('x',encoding='utf8') as f:
            for i,r in enumerate(items,1):f.write(json.dumps(dict(review_index=i,selection_scope='main150' if name.startswith('inputs') else 'supplement2_not_in_main150',**r),ensure_ascii=False,separators=(',',':'))+'\n')
    write(OUT/'plan.json',dict(frozen_at=datetime.now().astimezone().isoformat(timespec='seconds'),script_sha256=sha(Path(__file__)),seed=SEED,main_source_rows=2988,source_manifest_sha256=sha(SOURCE/'source-manifest.json'),candidate_manifest_sha256=sha(SOURCE/'candidate-manifest.json'),source_file_sha256=sha(SOURCE/'dialogue_review.candidate.jsonl'),main_sample=150,supplement_userstate_outside_main=2,strata=[dict(turns=k[0],long_over300=k[1],quota=v) for k,v in QUOTAS.items()],rubric=RUBRIC,mandatory_user_state_main=sum(state(r) for r in chosen),mandatory_repeated_groups_main=sum(len(groups[r['conversation_group']])>1 for r in chosen),all_six_8turn_opened=True,selection='fixed hash rank within turn/length cells, targeted state/repeated groups; NOT simple random or blind; no population error-rate estimate',group_rule='max1 per firstpair group; choose userstate if available else fixed seeded hash; no paraphrase independence claim',review_identity='independent AI agent full-text review, not original ChatGPT author; not expert, blinded review or model eval',review_contract='retain all original/derived messages and source hashes; no edits in accept; revision candidates separate, no user-text rewriting or silent approval',stop_scope='source text and complete turns only; these are no model generation raw/EOS receipts, so actual model stop not measurable',formal_ready=False,deployment=False,files={p.name:sha(p) for p in OUT.iterdir() if p.is_file()}))
    print(json.dumps(dict(main150_sha256=sha(OUT/'inputs.actual150.jsonl'),plan_sha256=sha(OUT/'plan.json'),supplement2_sha256=sha(OUT/'user-state-outside-dialogue.supplement2.jsonl'),content_characters=sum(sum(len(m['content']) for m in r['messages']) for r in chosen),source_unchanged=True)))

if __name__=='__main__':main()
