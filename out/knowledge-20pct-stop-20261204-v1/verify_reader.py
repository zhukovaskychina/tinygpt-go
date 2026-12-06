"""Reuse exact unchanged source views; freshly run actual full trainer preflight."""
import json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent;REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'scripts'))
from course_row_contract import canonical,digest,sha
from train_comprehensive_course import encode_dialog,persona_prefix,POOL_MEAN_MODE
from migrate_course_checkpoint import parameter_count
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def main():
    previous=ROOT.parent/'course-quality-repair-20261204-v1/reader-check-v4';prior=load(previous/'verification.json');package=load(previous/'manifest.reader-check.json');old_frozen=load(previous/'trainer-plan-only/frozen.json');export=ROOT/'export-v2';manifest=load(export/'manifest.json');out=ROOT/'reader-check';out.mkdir(exist_ok=False);views=out/'loader-views';views.mkdir()
    if prior['actual_trainer_plan_only_exit_code'] or sha(previous/'manifest.reader-check.json')!=old_frozen['manifest']['sha256']:raise ValueError('previous evidence drift')
    if sha(REPO/'scripts/train_comprehensive_course.py')!=prior['code_sha256']['trainer']:raise ValueError('trainer changed; use full fresh verifier')
    if sha(REPO/'out/units-contract-20m-20261203/reference/persona.json')!=old_frozen['persona']['sha256']:raise ValueError('persona changed; use full fresh verifier')
    registry=package['source_registry'];pools={};reused={};new_knowledge=export/'knowledge.new.jsonl';new_sha=sha(new_knowledge);registry[new_sha]={'path':str(new_knowledge.resolve()),'paths':[str(new_knowledge.resolve())],'replay_class':'new'}
    old_export=load(ROOT.parent/'course-quality-repair-20261204-v1/full-pass-v4/export/manifest.json')
    for name,item in manifest['files'].items():
        if sha(export/name)!=item['sha256']:raise ValueError('new export SHA drift')
        if not name.startswith('knowledge.') and item['sha256']!=old_export['files'][name]['sha256']:raise ValueError('unrelated pool changed')
    for pool,item in package['pools'].items():
        if pool=='knowledge':continue
        original=previous/item['path']
        if sha(original)!=item['sha256']:raise ValueError('previous loader view drift')
        os.link(original,views/(pool+'.jsonl'));pools[pool]={**item,'path':'loader-views/'+pool+'.jsonl'};reused[pool]=prior['checked_rows'][pool]
    vocab=list(load(previous/'vocabulary.candidate.json'));old_vocab_len=len(vocab);characters=set();rows=0
    with (views/'knowledge.jsonl').open('x',encoding='utf-8') as target:
        for line_no,line in enumerate(new_knowledge.open(encoding='utf-8'),1):
            row=json.loads(line);row['package_source']={'path':str(new_knowledge.resolve()),'sha256':new_sha,'line':line_no,'original_row_sha256':digest(row)};target.write(canonical(row)+'\n');rows+=1
            for m in row['messages']:characters.update(m['content'])
    vocab+=sorted(characters-set(vocab));encoder={c:i+2 for i,c in enumerate(vocab)};persona_path=REPO/'out/units-contract-20m-20261203/reference/persona.json';prefix=persona_prefix(load(persona_path));longest=0;aux=0
    for line in (views/'knowledge.jsonl').open(encoding='utf-8'):
        row=json.loads(line);ids,mask,answer,stop=encode_dialog(row,encoder,prefix);longest=max(longest,len(ids)-1);aux+=bool(answer)
        expected=prefix+''.join(('问：' if m['role']=='user' else '答：')+m['content']+'\n' for m in row['messages'])
        if ''.join(vocab[t-2] for t in ids[1:-1])!=expected or ids[0]!=0 or ids[-1]!=1 or not mask[-1] or len(ids)-1>2048:raise ValueError('actual encoder')
        if any(not mask[i] for i in answer+stop):raise ValueError('supervision mask')
    pools['knowledge']={'path':'loader-views/knowledge.jsonl','rows':rows,'sha256':sha(views/'knowledge.jsonl')}
    merge=load(ROOT/'merge-report.json');new_package={**package,'pools':pools,'source_registry':registry,'content_characters':package['content_characters']+merge['new_effective_content'],'gates_passed':False,'deployment':False}
    packaged=out/'manifest.reader-check.json';packaged.write_text(json.dumps(new_package,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');(out/'vocabulary.candidate.json').write_text(json.dumps(''.join(vocab),ensure_ascii=False)+'\n',encoding='utf-8')
    config={'dim':8,'layers':1,'heads':2,'context':2048,'vocab_size':len(vocab)+2,'gelu':True,'alibi':False};fixture=out/'encoding-only-fixture.json';fixture.write_text(json.dumps({'version':4,'config':config,'vocabulary':''.join(vocab),'weights':[0.0]*parameter_count(config)},ensure_ascii=False)+'\n',encoding='utf-8')
    print('fresh_knowledge_encoder_rows='+str(rows)+' unchanged_pool_rows_verified_by_SHA='+str(sum(reused.values())),flush=True)
    command=[sys.executable,'-B','-u',str(REPO/'scripts/train_comprehensive_course.py'),'--manifest',str(packaged),'--init',str(fixture),'--persona',str(persona_path),'--out',str(out/'trainer-plan-only'),'--mode',POOL_MEAN_MODE,'--plan-only']
    with (out/'trainer-plan.stdout.log').open('x',encoding='utf-8') as stdout,(out/'trainer-plan.stderr.log').open('x',encoding='utf-8') as stderr:result=subprocess.run(command,stdout=stdout,stderr=stderr)
    if result.returncode:raise ValueError('actual full trainer preflight failed; see stderr log')
    checked={**reused,'knowledge':rows};maximum={**prior['max_actual_inputs'],'knowledge':longest}
    report={'actual_trainer_plan_only_exit_code':0,'checked_rows':checked,'fresh_separate_encoder_rows':{'knowledge':rows},'unchanged_pool_separate_encoder_evidence_reused_by_exact_SHA':reused,'full_trainer_reencoded_all_rows':True,'max_actual_inputs':maximum,'joint_snapshot_vocab_characters':len(vocab),'prior_snapshot_vocab_ids_unchanged':True,'prior_snapshot_vocab_characters':old_vocab_len,'base_vocab_ids_unchanged':True,'model_weight_updates_performed':False,'twenty_million_student_trained':False,'formal_training_gate_opened':False,'global_split_assigned':False,'export_manifest_sha256':sha(export/'manifest.json'),'code_sha256':{'verifier':sha(__file__),'trainer':sha(REPO/'scripts/train_comprehensive_course.py')}}
    (out/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(canonical(report),flush=True)
if __name__=='__main__':main()
