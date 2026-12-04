"""Immutable-input full corpus audit and derived candidate export (no training)."""
import argparse
import collections
from datetime import datetime
import json
from pathlib import Path
from course_row_contract import canonical,digest,sha
from course_quality_rules import analyze


def run(source, out, patches=None):
    source=Path(source).resolve();out=Path(out).resolve();out.mkdir(exist_ok=False)
    manifest=json.loads((source/'manifest.json').read_text(encoding='utf-8'))
    patches=patches or {};staged=out/'staged';staged.mkdir();export=out/'export';export.mkdir()
    code_paths=[Path(__file__),Path(__file__).with_name('course_quality_rules.py'),Path(__file__).with_name('course_row_contract.py'),Path(__file__).with_name('validate_rule_expansion.py')]
    code_hashes={str(p.resolve()):sha(p) for p in code_paths}
    report={'started_at':datetime.now().astimezone().isoformat(timespec='seconds'),'code_sha256':code_hashes,'source_manifest':str(source/'manifest.json'),'source_manifest_sha256':sha(source/'manifest.json'),'source_rows':0,'changed_rows':0,'rules':collections.Counter(),'confidence':collections.Counter(),'coverage':collections.defaultdict(collections.Counter),'pools':collections.defaultdict(collections.Counter),'source_files':{},'training_ready':False,'deployment':False,'student_training_started':False}
    pending=set();pending_ids=set();examples=collections.defaultdict(list)
    with (out/'issues.jsonl').open('x',encoding='utf-8') as issues,(out/'repairs.jsonl').open('x',encoding='utf-8') as repairs:
        for filename,item in manifest['files'].items():
            path=source/filename
            if sha(path)!=item['sha256']:raise ValueError('source SHA mismatch: '+filename)
            count=0
            with (staged/filename).open('x',encoding='utf-8') as target,path.open(encoding='utf-8') as source_handle:
                for count,line in enumerate(source_handle,1):
                    original=json.loads(line);result=analyze(original,patches);row=result['row'];cap=row['capability']
                    locator={'file':str(path),'line':count,'id':original['id'],'source_record_sha256':digest(original)}
                    report['source_rows']+=1;report['changed_rows']+=result['changed'];report['pools'][cap]['original']+=1
                    report['pools'][cap]['changed']+=result['changed']
                    for key,value in result['coverage'].items():report['coverage'][key][value]+=1
                    for finding in result['findings']:
                        rule=finding['rule'];report['rules'][rule]+=1;report['confidence'][finding['confidence']]+=1
                        if len(examples[rule])<3:examples[rule].append({**locator,'finding':finding})
                    if result['findings']:issues.write(canonical({'source':locator,'findings':result['findings'],'original':original})+'\n')
                    if result['changed']:repairs.write(canonical({'source':locator,'new_id':row['id'],'findings':result['findings'],'before_messages':original['messages'],'after_messages':row['messages'],'before_answer_spans':original.get('answer_spans'),'after_answer_spans':row.get('answer_spans')})+'\n')
                    if result['quarantine']:pending.add(row['source_document_id']);pending_ids.add(row['id'])
                    target.write(canonical(row)+'\n')
                    if report['source_rows']%50000==0:print('audit_rows='+str(report['source_rows'])+' changed='+str(report['changed_rows'])+' pending_parents='+str(len(pending)),flush=True)
            if count!=item['rows'] or sha(path)!=item['sha256']:raise ValueError('source row count/SHA drift: '+filename)
            report['source_files'][filename]={'sha256':item['sha256'],'rows':count}
    files={};seen={};quarantined=duplicates=exported=0
    with (out/'quarantine.jsonl').open('x',encoding='utf-8') as quarantine,(out/'duplicates.jsonl').open('x',encoding='utf-8') as duplicate:
        for filename in manifest['files']:
            count=0;target_path=export/filename
            with target_path.open('x',encoding='utf-8') as target,(staged/filename).open(encoding='utf-8') as staged_handle:
                for line_no,line in enumerate(staged_handle,1):
                    row=json.loads(line);cap=row['capability']
                    if row['source_document_id'] in pending:
                        quarantine.write(canonical({'source_file':str(source/filename),'source_line':line_no,'reason':'direct_rule_match' if row['id'] in pending_ids else 'same_parent_as_flagged_row','candidate':row})+'\n')
                        quarantined+=1;report['pools'][cap]['quarantined']+=1;continue
                    key=digest(row['messages'])
                    if key in seen:
                        duplicate.write(canonical({'source_file':str(source/filename),'source_line':line_no,'id':row['id'],'same_messages_as':seen[key]})+'\n');duplicates+=1;report['pools'][cap]['duplicate']+=1;continue
                    seen[key]={'file':filename,'line':count+1,'id':row['id']};target.write(line);count+=1;exported+=1;report['pools'][cap]['exported']+=1
            files[filename]={'sha256':sha(target_path),'bytes':target_path.stat().st_size,'rows':count}
    if any(sha(p)!=code_hashes[str(p.resolve())] for p in code_paths):raise ValueError('audit code changed during run')
    if sha(source/'manifest.json')!=report['source_manifest_sha256']:raise ValueError('manifest changed during run')
    report.update(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),exported_rows=exported,quarantined_rows=quarantined,quarantined_parent_groups=len(pending),exact_duplicate_rows_removed=duplicates,limitations=['Rule matches in open-language text are suspicions, not independently adjudicated errors.','Mathematical and relational checks cover only explicitly supported grammars.','Tools validated for schema and call/result identity, not live MCP execution.','Source split/quality not promoted; final global split and model capability evaluation still required.','Knowledge grade coverage and corpus balance are reported, not fixed by blind relabeling or deleting dictionary facts.'])
    if report['source_rows']!=exported+quarantined+duplicates:raise AssertionError('row conservation')
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    frozen={'schema':manifest['schema'],'files':files,'source_rows':report['source_rows'],'exported_rows':exported,'exact_duplicate_rows_removed':duplicates,'quarantined_rows':quarantined,'rejections':0,'finished_at':report['finished_at'],'training_ready':False,'deployment':False,'parent_manifest_sha256':report['source_manifest_sha256'],'audit_report_sha256':sha(out/'report.json'),'rules_sha256':sha(Path(__file__).with_name('course_quality_rules.py')),'patches_sha256':digest(patches),'source_files':report['source_files']}
    (export/'manifest.json').write_text(json.dumps(frozen,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(canonical({key:report[key] for key in ('source_rows','changed_rows','exported_rows','quarantined_rows','quarantined_parent_groups','exact_duplicate_rows_removed','rules','coverage')}),flush=True)
    return report


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--patches',type=Path);args=p.parse_args()
    run(args.source,args.out,json.loads(args.patches.read_text(encoding='utf-8')) if args.patches else None)
if __name__=='__main__':main()
