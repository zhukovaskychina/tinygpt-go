"""Explicit source config -> uniform staging files. Never trains or grants admission."""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
from course_row_contract import canonical,convert,digest,sha,SCHEMA
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--sources',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);a=parser.parse_args()
    cfg=json.loads(a.sources.read_text(encoding='utf-8'));a.out.mkdir(parents=True,exist_ok=False)
    handles={};counts=Counter();seen={};rejections=Counter();changes_count=0;duplicates=0;rows_seen=0;longest=0
    with (a.out/'normalization.jsonl').open('x',encoding='utf-8') as edits,(a.out/'duplicates.jsonl').open('x',encoding='utf-8') as dup,(a.out/'rejected.jsonl').open('x',encoding='utf-8') as bad:
        try:
            for source in cfg['sources']:
                path=Path(source['path'])
                if sha(path)!=source['sha256']:raise ValueError('frozen source changed: '+str(path))
                for line_no,line in enumerate(path.open(encoding='utf-8-sig'),1):
                    rows_seen+=1
                    try:
                        raw=json.loads(line);row,changes=convert(raw,source,line_no)
                        key=digest(row['messages'])
                        if key in seen:
                            duplicates+=1;dup.write(canonical({'duplicate':row['provenance'],'retained':seen[key],'duplicate_pool':row['capability']})+'\n');continue
                        seen[key]=row['provenance'];count_key=row['capability']+'.'+row['source_origin_class'];filename=count_key+'.jsonl'
                        if filename not in handles:handles[filename]=(a.out/filename).open('x',encoding='utf-8')
                        handles[filename].write(canonical(row)+'\n');counts[count_key]+=1
                        longest=max(longest,sum(len(m['content'])+3 for m in row['messages'])+100)
                        if changes:
                            changes_count+=1;edits.write(canonical({'id':row['id'],'source':row['provenance'],'changes':changes})+'\n')
                    except (ValueError,KeyError,TypeError,IndexError) as error:
                        reason=str(error);rejections[reason]+=1;bad.write(canonical({'path':str(path),'sha256':source['sha256'],'line':line_no,'reason':reason})+'\n')
                if sha(path)!=source['sha256']:raise ValueError('source mutated during export')
        finally:
            for f in handles.values():f.close()
    files={p.name:{'sha256':sha(p),'bytes':p.stat().st_size,'rows':counts[p.stem]} for p in sorted(a.out.glob('*.jsonl')) if p.name not in ('normalization.jsonl','duplicates.jsonl','rejected.jsonl')}
    manifest={'schema':SCHEMA,'finished_at':datetime.now().astimezone().isoformat(timespec='seconds'),'source_config_sha256':sha(a.sources),'source_files':cfg['sources'],'files':files,'source_rows':rows_seen,'exported_rows':sum(counts.values()),'counts':dict(counts),'normalization_rows':changes_count,'exact_duplicate_rows_removed':duplicates,'rejections':dict(rejections),'max_conservative_length':longest,'frozen_source_messages_recoverable':True,'training_ready':False,'deployment':False,'global_split_assigned':False,'final_tokenizer_checked':False,'training_weights_changed':False,'code_sha256':{'adapter':sha(Path(__file__).with_name('course_row_contract.py')),'exporter':sha(__file__)}}
    (a.out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(canonical({k:v for k,v in manifest.items() if k not in ('source_files','files')}))
if __name__=='__main__':main()
