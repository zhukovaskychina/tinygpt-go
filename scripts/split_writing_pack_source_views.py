"""Mechanical old/new pack views; retain each selected QA row without mutation."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(b):return hashlib.sha256(b if isinstance(b,bytes) else b.encode('utf8')).hexdigest()
def digest(x):return sha(canonical(x))
def read(p):return [json.loads(s) for s in p.read_text(encoding='utf8').splitlines() if s.strip()]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--ledger',required=True);ap.add_argument('--out',required=True);a=ap.parse_args()
    base=ROOT/a.ledger;out=ROOT/a.out
    if out.exists():raise ValueError('output_exists_refuse_overwrite')
    summary=json.loads((base/'summary.json').read_text(encoding='utf8'))
    filenames=('rows.current-candidates.actual.jsonl','source-origin.rows.actual.jsonl','parents.selected.actual.jsonl')
    for name in filenames:assert sha((base/name).read_bytes())==summary['files'][name]
    rows=read(base/filenames[0]);origins=read(base/filenames[1]);parents=read(base/filenames[2]);assert len(rows)==len(origins)
    lookup={x['parent_document_id']:x for x in parents};groups={};maps={}
    for i,(row,origin) in enumerate(zip(rows,origins),1):
        assert digest(row)==origin['row_canonical_sha256'] and row['parent_document_id']==origin['parent_document_id']
        kind=origin['origin'];assert kind in ('old','new','unknown')
        groups.setdefault(kind,[]).append(row)
        maps.setdefault(kind,[]).append(dict(pack_line_one_based=len(groups[kind]),ledger_line_one_based=i,row_canonical_sha256=digest(row),messages_canonical_sha256=row['messages_canonical_sha256'],row_id=row['row_id'],parent_document_id=row['parent_document_id'],parent_canonical_sha256=digest(lookup[row['parent_document_id']]),origin=kind,source_group_key=origin['source_group_key'],original_source=row['source'],init_exposure_unknown=True))
    out.mkdir(parents=True);files={};counts={}
    for kind,values in groups.items():
        for suffix,data in [('qa',values),('bindings',maps[kind])]:
            p=out/f'{kind}.actual{len(values)}.{suffix}.jsonl'
            with p.open('x',encoding='utf8',newline='\n') as f:
                for x in data:f.write(canonical(x)+'\n')
            files[p.name]=sha(p.read_bytes())
        counts[kind]=dict(QA_rows=len(values),unique_parent_ids=len({x['parent_document_id'] for x in values}))
    assert sum(v['QA_rows'] for v in counts.values())==len(rows)
    manifest=dict(purpose='B pack source views; old/new are traceable corpus origins, not init exposure claims',source_ledger=str(base.relative_to(ROOT)).replace('\\','/'),source_files={name:summary['files'][name] for name in filenames},files=files,counts=counts,each_QA_row_canonical_unchanged=True,source_group_split_frozen=False,exposure_frozen=False,final_tokenizer_codec_pending=True,training_ready=False,deployment=False)
    with (out/'manifest.json').open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(canonical(manifest))
if __name__=='__main__':main()
