"""Full exported data through the real encoder and real trainer --plan-only."""
from collections import Counter
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent;REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'scripts'))
from course_row_contract import canonical,digest,sha
from train_comprehensive_course import BASE_QUOTAS,POOL_MEAN_MODE,encode_dialog,persona_prefix
from migrate_course_checkpoint import parameter_count
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--export',type=Path,default=ROOT/'export-v1');parser.add_argument('--out',type=Path,default=ROOT/'training-reader-check');args=parser.parse_args()
    export=args.export;manifest=json.loads((export/'manifest.json').read_text(encoding='utf-8'))
    out=args.out;out.mkdir(exist_ok=False);views=out/'loader-views';views.mkdir()
    persona_path=REPO/'out/units-contract-20m-20261203/reference/persona.json';persona=json.loads(persona_path.read_text(encoding='utf-8'));prefix=persona_prefix(persona)
    vocab=json.loads((REPO/'out/units-contract-20m-20261203/reference/run1-vocab.json').read_text(encoding='utf-8'))
    if isinstance(vocab,dict):vocab=vocab['vocabulary']
    vocab=list(vocab);old_vocab=len(vocab);characters=set(prefix+'问：答：\n')
    handles={k:(views/(k+'.jsonl')).open('x',encoding='utf-8') for k in BASE_QUOTAS};counts=Counter();registry={};content=0
    try:
        for name,item in manifest['files'].items():
            path=export/name
            if sha(path)!=item['sha256']:raise ValueError('export SHA drift')
            origin=name.rsplit('.',2)[1];registry[item['sha256']]={'path':str(path.resolve()),'paths':[str(path.resolve())],'replay_class':origin}
            for line_no,line in enumerate(path.open(encoding='utf-8'),1):
                row=json.loads(line);pool=row['capability'];counts[pool]+=1
                row['package_source']={'path':str(path.resolve()),'sha256':item['sha256'],'line':line_no,'original_row_sha256':digest(row)}
                handles[pool].write(canonical(row)+'\n')
                for m in row['messages']:characters.update(m['content']);content+=len(m['content'])
    finally:
        for f in handles.values():f.close()
    if set(counts)!=set(BASE_QUOTAS):raise ValueError('missing named training pool')
    known=set(vocab);vocab.extend(sorted(characters-known));encoder={c:i+2 for i,c in enumerate(vocab)}
    checked=Counter();aux=Counter();longest=Counter();supervised=Counter()
    for pool in BASE_QUOTAS:
        for line in (views/(pool+'.jsonl')).open(encoding='utf-8'):
            row=json.loads(line);ids,mask,answer,stop=encode_dialog(row,encoder,prefix)
            if ids[0]!=0 or ids[-1]!=1 or not mask[-1] or len(ids)!=len(mask) or len(ids)-1>2048:raise ValueError('actual encoder boundary/context')
            expected=prefix+''.join(('问：' if m['role']=='user' else '答：')+m['content']+'\n' for m in row['messages'])
            actual=''.join(vocab[token-2] for token in ids[1:-1])
            if actual!=expected:raise ValueError('actual tokenizer roundtrip/metadata leakage')
            if len(stop)!=len(row['messages'])//2+1 or any(not mask[i] for i in stop+answer):raise ValueError('actual stop/answer supervision')
            # Labels belong only to the internal speaker encoding, never task routing.
            if any(not row['messages'][span['message_index']]['content'][span['start']:span['end']].strip() for span in row.get('answer_spans',[])):raise ValueError('empty source answer span')
            checked[pool]+=1;aux[pool]+=bool(answer);longest[pool]=max(longest[pool],len(ids)-1);supervised[pool]+=sum(mask)
        print('actual_encoder_pool='+pool+' rows='+str(checked[pool]),flush=True)
    (out/'vocabulary.candidate.json').write_text(json.dumps(''.join(vocab),ensure_ascii=False)+'\n',encoding='utf-8')
    config={'dim':8,'layers':1,'heads':2,'context':2048,'vocab_size':len(vocab)+2,'gelu':True,'alibi':False}
    checkpoint={'version':4,'config':config,'vocabulary':''.join(vocab),'weights':[0.0]*parameter_count(config)}
    fixture=out/'encoding-only-fixture.json';fixture.write_text(json.dumps(checkpoint,ensure_ascii=False)+'\n',encoding='utf-8')
    packaged={'schema':'balanced-course-package-v2','training_mode':POOL_MEAN_MODE,'gates_passed':False,'deployment':False,'content_characters':content,'source_registry':registry,'pools':{k:{'path':'loader-views/'+k+'.jsonl','rows':counts[k],'sha256':sha(views/(k+'.jsonl'))} for k in BASE_QUOTAS}}
    p=out/'manifest.reader-check.json';p.write_text(json.dumps(packaged,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    command=[sys.executable,'-B',str(REPO/'scripts/train_comprehensive_course.py'),'--manifest',str(p),'--init',str(fixture),'--persona',str(persona_path),'--out',str(out/'trainer-plan-only'),'--mode',POOL_MEAN_MODE,'--plan-only']
    result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
    (out/'trainer-plan.stdout.log').write_text(result.stdout,encoding='utf-8');(out/'trainer-plan.stderr.log').write_text(result.stderr,encoding='utf-8')
    if result.returncode:raise RuntimeError('real trainer plan-only failed: '+result.stderr[-1800:])
    report={'actual_training_encoder_checked':True,'actual_trainer_plan_only_exit_code':result.returncode,'checked_rows':dict(checked),'answer_aux_rows':dict(aux),'max_actual_inputs':dict(longest),'supervised_tokens':dict(supervised),'base_vocab_ids_unchanged':True,'base_vocab_characters':old_vocab,'joint_snapshot_vocab_characters':len(vocab),'not_final_frozen_vocabulary':True,'checkpoint_fixture_only':True,'model_weight_updates_performed':False,'twenty_million_student_trained':False,'formal_training_gate_opened':False,'global_split_assigned':False,'export_manifest_sha256':sha(export/'manifest.json'),'code_sha256':{'trainer':sha(REPO/'scripts/train_comprehensive_course.py'),'verifier':sha(__file__)}}
    (out/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(canonical(report))
if __name__=='__main__':main()
