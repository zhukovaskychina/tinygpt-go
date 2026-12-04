"""Hash-only remote baseline; never includes source essay text or model weights."""
import argparse
import hashlib
import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(x):return hashlib.sha256(x if isinstance(x,bytes) else x.encode('utf8')).hexdigest()
def rows(p):return [json.loads(s) for s in p.read_text(encoding='utf8').splitlines() if s.strip()]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True);a=ap.parse_args();out=ROOT/a.out
    if out.exists():raise ValueError('output_exists_refuse_overwrite')
    base=ROOT/'data/balanced-writing-v1/current-writing-mechanical-admission-ledger-v3'
    expected={'parents.selected.actual.jsonl':'09e0338050bd454a9735d34e8bf86073fc8c6fce99a6f1ea0c1b7fe08218f7a1','rows.current-candidates.actual.jsonl':'c652ffe72c2516697a913f65e51d983d69c109c1577069549f3895fe67102698'}
    for name,h in expected.items():assert sha((base/name).read_bytes())==h
    parents=rows(base/'parents.selected.actual.jsonl');qa=rows(base/'rows.current-candidates.actual.jsonl');assert len(parents)==4214 and len(qa)==4547
    summary=[]
    for p in parents:
        raw=p['selected_raw_body'];flat=p['selected_body_for_existing_messages']
        assert sha(raw)==p['selected_raw_body_sha256'] and sha(flat)==p['selected_message_body_sha256']
        summary.append(dict(parent_id=p['parent_document_id'],raw_body_sha256=sha(raw),single_paragraph_body_sha256=sha(flat),whitespace_removed_body_sha256=sha(''.join(flat.split())),grade=p['grade'],scope_kind=p['scope_kind']))
    assert len({p['parent_id'] for p in summary})==4214
    assert len({p['whitespace_removed_body_sha256'] for p in summary})==4214
    high=sum(p['grade'] in (4,5,6) and p['scope_kind']=='declared_complete_scope_not_new_certification' for p in summary);assert high==1741
    seen=dict(raw_body_sha256=sorted({p['raw_body_sha256'] for p in summary}),single_paragraph_body_sha256=sorted({p['single_paragraph_body_sha256'] for p in summary}),whitespace_removed_body_sha256=sorted({p['whitespace_removed_body_sha256'] for p in summary}),QA_messages_canonical_sha256=sorted({x['messages_canonical_sha256'] for x in qa}))
    ref=ROOT/'out/units-contract-20m-20261203/reference'
    refs={'persona.json':'14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51','run1-vocab.json':'07bf6fe8ca7f61f8e84f5ba7531eda053a879194fc7ee6cfa2dce1fe8bea31ab'}
    for name,h in refs.items():assert sha((ref/name).read_bytes())==h
    out.mkdir(parents=True)
    with (out/'parents.hash-only.actual4214.jsonl').open('x',encoding='utf8',newline='\n') as f:
        for p in summary:f.write(canon(p)+'\n')
    with (out/'seen-hashes.json').open('x',encoding='utf8',newline='\n') as f:f.write(canon(seen)+'\n')
    for name,h in refs.items():
        shutil.copyfile(ref/name,out/name);assert sha((out/name).read_bytes())==h
    stats=dict(parent_count=4214,QA_exposure_rows=4547,high_grade_declared_complete_scope_parents=1741,minimum_parent_target=6000,remaining_parent_target=1786,minimum_high_grade_declared_complete_scope_target=3000,remaining_high_grade_scope_target=1259,grades=dict(Counter(str(p['grade']) for p in summary)),scope_kind_counts=dict(Counter(p['scope_kind'] for p in summary)),seen_hash_counts={k:len(v) for k,v in seen.items()},body_text_included=False,old1939_originals_included=False,source_scope_quality_not_independently_certified=True)
    with (out/'statistics.json').open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(stats,ensure_ascii=False,indent=2)+'\n')
    manifest=dict(created_at=datetime.now().astimezone().isoformat(),purpose='remote unattended teacher generation mechanical baseline only; no student training',source_ledger=str(base.relative_to(ROOT)).replace('\\','/'),source_ledger_files=expected,reference_sources={str((ref/name).relative_to(ROOT)).replace('\\','/'):h for name,h in refs.items()},files={p.name:dict(sha256=sha(p.read_bytes()),bytes=p.stat().st_size) for p in sorted(out.iterdir())},parent_hash_schema_keys=list(summary[0]),dedupe_normalization='Python Unicode str.split whitespace removal then UTF8 SHA256; hashes of selected raw and selected single-paragraph text also retained',vocab_policy='reference original bytes/IDs unchanged; use append-only prospective encoding for new characters; final shared vocabulary remains coordinator-owned',no_source_essay_text=True,no_model_weights=True,no_content_audit=True,statistics=stats,training_ready=False,deployment=False)
    with (out/'manifest.json').open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(canon(dict(out=str(out),manifest_sha256=sha((out/'manifest.json').read_bytes()),files=manifest['files'],statistics=stats)))
if __name__=='__main__':main()
