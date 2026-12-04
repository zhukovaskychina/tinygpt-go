"""Bind completed source bytes; join writing jobs by ID/hash, never by row order."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parent;REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'scripts'))
from course_row_contract import canonical,digest,sha
def rows(p):return [json.loads(x) for x in Path(p).read_text(encoding='utf-8').splitlines()]
def write(p,values):
    with p.open('x',encoding='utf-8') as f:
        for r in values:f.write(canonical(r)+'\n')
def source(path,**kw):return {'path':str(path.resolve()),'sha256':sha(path),**kw}
def main():
    wrapped=ROOT/'bound-sources-v2';wrapped.mkdir(exist_ok=False);config=[]
    ledger=REPO/'data/balanced-writing-v1/current-writing-mechanical-admission-ledger-v3';summary=json.loads((ledger/'summary.json').read_text(encoding='utf-8'))
    for name in ('rows.current-candidates.actual.jsonl','source-origin.rows.actual.jsonl'):
        if sha(ledger/name)!=summary['files'][name]:raise ValueError('writing ledger source SHA')
    base=rows(ledger/'rows.current-candidates.actual.jsonl');origins=rows(ledger/'source-origin.rows.actual.jsonl');essays=[]
    for r,origin in zip(base,origins):
        if digest(r)!=origin['row_canonical_sha256'] or r['parent_document_id']!=origin['parent_document_id']:raise ValueError('writing origin row mismatch')
        essays.append({**r,'capability':'essay','source_origin_class':origin['origin'],'quality_status':'user-authorized-format-only-originals-v1' if origin['origin']=='old' else 'retained source status; no new semantic audit'})
    manifest_path=REPO/'out/balanced-course-training-20261203/unattended-writing-6000-20261204-v1/source-input-manifest.json';manifest=json.loads(manifest_path.read_text(encoding='utf-8'));added=set()
    for batch in manifest['batches']:
        jobfile=Path(batch['jobs']);qfile=Path(batch['questions']);rawfile=ROOT/'raw-writing'/(batch['id']+'.raw.jsonl')
        if sha(jobfile)!=batch['jobs_sha256'] or sha(qfile)!=batch['questions_sha256']:raise ValueError('writing input SHA mismatch')
        jobs={r['id']:r for r in rows(jobfile)};questions={r['parent_document_id']:r for r in rows(qfile)};raws=rows(rawfile)
        if set(jobs)!=set(questions) or len(raws)!=batch['rows']:raise ValueError('writing join coverage')
        for r in raws:
            pid=r['job_id'];job=jobs[pid];q=questions[pid]
            if pid in added or r['job_sha256']!=digest(job) or r['input_sha256']!=digest({'system':job['system'],'prompt':job['prompt']}):raise ValueError('writing raw/input identity')
            if r['finish_reason']!='eos' or not r['raw_text'].strip():raise ValueError('unfinished writing output')
            added.add(pid)
            essays.append({'id':pid,'capability':'essay','category':'teacher-writing','parent_document_id':pid,'grade':q['grade'],'source_origin_class':'new','split':q.get('split'),'quality_status':'teacher-distilled-not-independently-content-audited','messages':[{'role':'user','content':q['final_question']},{'role':'assistant','content':r['raw_text']}],'metadata':{'raw_generation_file':str(rawfile.resolve()),'raw_generation_file_sha256':sha(rawfile),'raw_job_id':pid,'teacher_job_sha256':r['job_sha256'],'student_question_sha256':q['final_question_sha256'],'student_question_is_not_teacher_authoring_prompt':True,'source_grade':q['grade'],'parent_document_id':pid}})
    if len(base)!=4547 or len(added)!=1786 or len({r['parent_document_id'] for r in essays})!=6000:raise ValueError('essay source parent coverage not 6000')
    essay_path=wrapped/'essay-source-bindings.jsonl';write(essay_path,essays);config.append(source(essay_path,pool='essay',origin_field='source_origin_class'))
    original=REPO/'out/gpu2-five-skills-distill-20261204-v1/collected/finalized/candidates.jsonl';primary=[]
    for r in rows(original):
        r=dict(r)
        if r['capability']=='cot':
            family=int(r['category'].rsplit('-',1)[-1]);r['capability']='math' if family<=5 else 'reasoning';r['format']='trace' if family<=5 else 'proof';r['metadata']={**r['metadata'],'source_original_capability':'cot','offline_family_pool_correction':True}
        primary.append(r)
    primary_path=wrapped/'five-skills-source-bindings.jsonl';write(primary_path,primary)
    config.append(source(primary_path,replay_class='new',terminal_answer_marker='答案：',terminal_answer_pools=['math','reasoning']))
    coverage=REPO/'out/selfintro-mcp-cot-coverage-20261204-v1';m=json.loads((coverage/'coverage-manifest.json').read_text(encoding='utf-8'))
    for item in m['files']:
        p=coverage/item['path']
        if sha(p)!=item['sha256']:raise ValueError('coverage source SHA mismatch')
        desc=source(p,replay_class='new')
        if item['name'] in ('new_short_traces','existing_selected_traces','derived_comparison_remainder'):desc.update(terminal_answer_marker='答案：',terminal_answer_pools=['math','reasoning'])
        config.append(desc)
    config.append(source(REPO/'data/poetry-balanced-course-v1/train.jsonl',pool='poetry',replay_class='new',quality_status='source-exact taught-poem inventory; no new semantic audit'))
    cot=REPO/'data/cot-7m/v1/train.jsonl'
    if not cot.exists():
        profile=json.loads((REPO/'out/balanced-course-training-20261203/ten-pool-mechanical-source-inventory-v1/cot-legacy-source68533.profile.json').read_text(encoding='utf-8'))
        cot=Path(profile['path'])
        if sha(cot)!=profile['sha256']:raise ValueError('legacy source registry SHA mismatch')
    config.append(source(cot,pool='cot',format='proof',replay_class='old',quality_status='legacy full proof source; complete steps not independently certified'))
    payload={'schema':'tinygpt-course-source-list-v1','sources':config,'note':'staging conversion only, not formal source selection or admission; all splits unassigned'}
    with (ROOT/'sources.completed.json').open('x',encoding='utf-8') as f:f.write(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
    print(canonical({'essay_QA_rows':len(essays),'essay_parent_count':6000,'new_writing_rows':len(added),'sources':len(config)}))
if __name__=='__main__':main()
