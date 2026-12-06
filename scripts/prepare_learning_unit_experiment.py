"""Build a new matched sibling snapshot without editing frozen histories."""
import array,hashlib,json,math,shutil,sys
from collections import defaultdict
from pathlib import Path
from course_learning_units import learning_scales,body_tokens
from typed_exposure_schedule import make_plan

REPO=Path(__file__).resolve().parents[1]
BASE=REPO/'out/elementary-exposure-policy-20261205-v2'
ROOT=REPO/'out/elementary-learning-unit-repair-20261205-v1'
REMOTE='/root/autodl-tmp/'+ROOT.name

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):
    with p.open('x',encoding='utf8') as f:json.dump(x,f,ensure_ascii=False,indent=2)

def main():
    if ROOT.exists():raise FileExistsError(ROOT)
    for folder in ('scripts','tools','source','package/scales','reports','reference'): (ROOT/folder).mkdir(parents=True,exist_ok=True)
    for folder in ('scripts','tools'):
        for path in (BASE/folder).glob('*.py'):shutil.copyfile(path,ROOT/folder/path.name)
    for name in ('course_learning_units.py','test_course_learning_units.py','test_learning_unit_trainer.py'):
        shutil.copyfile(REPO/'scripts'/name,ROOT/'scripts'/name)
    shutil.copyfile(BASE/'source/run_typed_experiment_v3.py',ROOT/'source/comparator-controller.py')
    shutil.copyfile(BASE/'reference/AGENTS.at-authorization.md',ROOT/'reference/AGENTS.at-authorization.md')
    m=json.loads((BASE/'package/manifest.training.json').read_text(encoding='utf8'))
    prior={}
    for key,desc in m['prior_exposures'].items():
        path=REPO/'out/elementary-unified-repair-20261204-v1/closing-evidence-v1/student-training-v1'/Path(desc['path']).name
        prior[key]=path.read_bytes();assert sha(path)==desc['sha256']
    plan=make_plan({k:v['rows'] for k,v in m['pools'].items()},m['component_weights'],m['exposure_policies'],prior,128)
    assert (plan['steps'],plan['total_visits'])==(4413,564813)
    summaries={}
    for key,desc in m['pools'].items():
        remote=desc['path'];suffix=remote.removeprefix('/root/autodl-tmp/');path=REPO/'out'/suffix
        assert sha(path)==desc['sha256'],key
        rows=[json.loads(x) for x in path.read_text(encoding='utf8').splitlines()];assert len(rows)==desc['rows']
        mode='poem-work' if key=='poetry.new' else 'body-token' if desc['capability'] in ('essay','dialogue') else 'row'
        scales=learning_scales(rows,plan['eligible_indices'][key],mode)
        blob=array.array('d',scales)
        if sys.byteorder!='little':blob.byteswap()
        target=ROOT/'package/scales'/(key+'.f64le');target.write_bytes(blob.tobytes())
        desc['objective_scales']=dict(path=REMOTE+'/package/scales/'+target.name,sha256=sha(target),rows=len(rows),dtype='float64-le',mode=mode,mean_over_eligible=1.,whole_work_full_body_share=.8 if mode=='poem-work' else None)
        summary=dict(mode=mode,rows=len(rows),eligible=len(plan['eligible_indices'][key]),scale_sum=math.fsum(scales),min=min(scales),max=max(scales),scale_sha256=sha(target),body_tokens=sum(body_tokens(rows[i]) for i in plan['eligible_indices'][key]),source_weight=m['component_weights'][key])
        if mode=='poem-work':
            summary['whole_body_global_objective_before']=.04*sum(r['category']=='tang300_recitation' for r in rows)/len(rows)
            summary['whole_body_global_objective_after']=.04*sum(s for r,s in zip(rows,scales) if r['category']=='tang300_recitation')/len(rows)
            assert math.isclose(summary['whole_body_global_objective_after'],.032,abs_tol=1e-12)
        summaries[key]=summary
    m['learning_unit_objective']=dict(schema='course-learning-units-v1',user_instruction='需要你解决这个问题。',approved=True,comparison_init=m['required_init'],comparison='Same989c init/prior/data/finite visits/seed/batch/lr/aux, new sibling. Failed99d140 not used as init and its ledger is not reset.',policies={'poetry':'equal work; full body80%, other questions20%','prose_dialogue':'supervised body-token measure','other':'equal eligible row; unchanged answer/critical/stop objectives'},source_weights_unchanged=True,new_student_visits=564813,extra_epochs_authorized=False,deployment=False)
    m['experiment']=ROOT.name
    save(ROOT/'package/manifest.training.json',m);save(ROOT/'reports/objective-measure-plan.json',summaries)
    save(ROOT/'reports/preparation.json',dict(inventory=587542,active=499545,visits=564813,steps=4413,batch=128,tail=77,comparator_manifest_sha256=sha(BASE/'package/manifest.training.json'),manifest_sha256=sha(ROOT/'package/manifest.training.json'),data_unchanged=True,initialization_unchanged=True,cap_and_prior_unchanged=True,deployment=False))
    print(json.dumps(dict(root=str(ROOT),poetry=summaries['poetry.new'],steps=4413),ensure_ascii=False))

if __name__=='__main__':main()
