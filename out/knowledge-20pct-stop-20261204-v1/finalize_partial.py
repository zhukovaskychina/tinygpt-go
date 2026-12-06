"""Merge new mechanically checked knowledge while preserving all other pools."""
import collections,json,shutil,sys
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parent;REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'scripts'));sys.path.insert(0,str(ROOT/'source'))
from course_row_contract import canonical,convert,digest,sha,checked_messages
from course_content_budget import ContentAudit
from knowledge_checks import admit,question_key,parse_card
import re

def main():
    config=json.loads((ROOT/'input-manifest.json').read_text(encoding='utf-8'));collected=ROOT/'collected';progress=json.loads((collected/'progress.json').read_text(encoding='utf-8'))
    if progress['status'] not in ('complete','stopped') or progress['model_load_count']!=1:raise ValueError('teacher run incomplete or residency differs')
    for name,value in progress['output_sha256'].items():
        if sha(collected/'outputs'/name)!=value:raise ValueError('raw/candidate SHA drift')
    if sha(ROOT/'input-manifest.json')!=progress['input_manifest_sha256']:raise ValueError('input SHA drift')
    for name,value in progress['code_sha256'].items():
        if sha(ROOT/'source'/name)!=value:raise ValueError('generation source SHA drift')
    source=Path(config['base_manifest']).parent
    if sha(source/'manifest.json')!=config['base_manifest_sha256']:raise ValueError('base manifest drift')
    base=json.loads((source/'manifest.json').read_text(encoding='utf-8'));out=ROOT/'export-v2';out.mkdir(exist_ok=False)
    for name,item in base['files'].items():
        if sha(source/name)!=item['sha256']:raise ValueError('base source drift')
        if not name.startswith('knowledge.'):shutil.copyfile(source/name,out/name)
    original=source/'knowledge.new.jsonl';candidate=collected/'outputs/candidates.jsonl';candidate_sha=sha(candidate);descriptor={'path':str(candidate.resolve()),'sha256':candidate_sha,'pool':'knowledge','replay_class':'new'}
    raw={}
    for line in (collected/'outputs/raw-generations.jsonl').open(encoding='utf-8'):
        r=json.loads(line)
        if r['id'] in raw:raise ValueError('duplicate generation ID')
        raw[r['id']]=r
    forbidden=re.compile('|'.join(map(re.escape,json.loads((ROOT/'inputs/forbidden-entities.json').read_text(encoding='utf-8')))))
    seen=set();questions=set();audit=ContentAudit();before=ContentAudit();new=ContentAudit();domains=collections.Counter();grades=collections.Counter();parents=collections.Counter();samples={};added=0;selected_characters=0
    with (out/'knowledge.new.jsonl').open('x',encoding='utf-8') as target:
        for line in original.open(encoding='utf-8'):
            row=json.loads(line);audit.add(row);before.add(row);seen.add(digest(row['messages']));questions.add(question_key(row['messages'][0]['content']));target.write(line)
        for line_no,line in enumerate(candidate.open(encoding='utf-8'),1):
            if selected_characters>=360000:break
            row=json.loads(line);receipt=raw[row['metadata']['raw_generation_id']];_,items=parse_card(receipt['parse_text']);expected=admit(canonical(items[row['metadata']['raw_qa_index']-1]),receipt['finish_reason'],forbidden)
            if row['messages']!=expected or row['metadata']['raw_generation_id']!=receipt['id']:raise ValueError('raw answer changed')
            fixed,edits=convert(row,descriptor,line_no);checked_messages(fixed['messages']);key=digest(fixed['messages']);qkey=question_key(fixed['messages'][0]['content'])
            if key in seen or qkey in questions:raise ValueError('duplicate escaped generation gate')
            seen.add(key);questions.add(qkey);audit.add(fixed);new.add(fixed);added+=1;selected_characters+=sum(len(m['content']) for m in fixed['messages']);target.write(canonical(fixed)+'\n')
            meta=fixed['metadata'];domains[meta['domain']]+=1;grades[str(meta['grade'])]+=1;parents[fixed['source_document_id']]+=1
            if meta['domain'] not in samples:samples[meta['domain']]=fixed
    files={}
    for name,item in base['files'].items():
        path=out/name;files[name]={'sha256':sha(path),'bytes':path.stat().st_size,'rows':item['rows']+(added if name=='knowledge.new.jsonl' else 0)}
        if name!='knowledge.new.jsonl' and files[name]['sha256']!=item['sha256']:raise ValueError('unrelated pool changed')
    old_total=config['base_effective_content'];old_knowledge=before.report()['gate_semantic_content_characters'];new_knowledge=audit.report()['gate_semantic_content_characters'];new_content=new_knowledge-old_knowledge;total=old_total+new_content;ratio=new_knowledge/total
    if not 360000<=new_content<=360400:raise ValueError('requested 20% selection boundary not reached')
    report={'finished_at':datetime.now().astimezone().isoformat(timespec='seconds'),'base_manifest_sha256':config['base_manifest_sha256'],'user_requested_stop_fraction_of_added_target':0.2,'new_content_selection_target':360000,'original_five_percent_target_superseded':True,'teacher_generation_status':progress['status'],'teacher_generated_rows_before_prefix_selection':progress['accepted_rows'],'teacher_generated_characters_before_prefix_selection':progress['accepted_characters'],'added_rows':added,'knowledge_rows_before':17505,'knowledge_rows_after':17505+added,'total_rows_after':base['exported_rows']+added,'base_effective_content':old_total,'new_effective_content':new_content,'total_effective_content_pre_global_recheck':total,'knowledge_effective_content_before':old_knowledge,'knowledge_effective_content_after':new_knowledge,'knowledge_ratio_before':old_knowledge/old_total,'knowledge_ratio_after_pre_global_recheck':ratio,'grade_counts':dict(grades),'domain_counts':dict(domains),'topic_parent_groups':len(parents),'max_rows_per_topic_parent':max(parents.values()),'all_other_pool_files_sha256_unchanged':True,'teacher_model_load_count':progress['model_load_count'],'teacher_finished_at':progress['finished_at'],'quality_status':'teacher-distilled-not-independently-content-audited','student_training_started':False,'training_ready':False,'deployment':False,'actual_training_reader_checked':False}
    (ROOT/'merge-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    manifest={'schema':'tinygpt-course-row-v1','files':files,'source_rows':report['total_rows_after'],'exported_rows':report['total_rows_after'],'exact_duplicate_rows_removed':0,'rejections':0,'training_ready':False,'deployment':False,'finished_at':report['finished_at'],'parent_manifest_sha256':config['base_manifest_sha256'],'new_source_sha256':candidate_sha}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (ROOT/'samples.json').write_text(json.dumps(samples,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(canonical(report))
if __name__=='__main__':main()
