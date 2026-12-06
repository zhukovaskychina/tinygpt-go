"""CPU scalar logistic-CE proof example, NOT a trainer or frozen student recipe."""
from pathlib import Path
from fractions import Fraction
from collections import Counter
from datetime import datetime
import hashlib,json,math,random,sys,os,tempfile,unittest

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
POOL_NAMES=['essay','dialogue','user_state','reading','knowledge','poetry','math','reasoning','tools','cot']
WEIGHTS=list(map(lambda n:Fraction(n,100),[20,12,10,12,12,6,12,8,4,4]))
TOY_ROWS=[5,7,11,13,17,19,67,101,23,29]
TOY_UPDATES=4

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,obj):
    with p.open('x',encoding='utf8') as f:json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def bi(v,t,s):return ((t+1)*v)//s-(t*v)//s
def softplus(x):return max(x,0)+math.log1p(math.exp(-abs(x)))
def sigmoid(x):return 1/(1+math.exp(-x)) if x>=0 else math.exp(x)/(1+math.exp(x))

def make_row(pool,row):
    # Symbolic token positions only; not the real Go encoder or a GPT.
    length=6+(row+pool)%5
    values=[]
    for j in range(length):
        x=((row*17+pool*11+j*7)%31-15)/8
        offset=((row+pool+j)%7-3)/10
        mask=j>=2 and j!=3
        aux=mask and pool in [2,6,7] and j in [2,4]
        stop=mask and j in [length-2,length-1]
        values.append(dict(x=x,offset=offset,y=(row+pool+j)%2,mask=mask,aux=aux,stop=stop))
    assert values[-1]['mask'] and values[-1]['stop']
    return values

def reference_row(tokens,theta,aux_weight):
    # Independent row means, followed by the explicit convex auxiliary mixture.
    ce=[softplus(theta*t['x']+t['offset'])-t['y']*(theta*t['x']+t['offset']) for t in tokens]
    g=[t['x']*(sigmoid(theta*t['x']+t['offset'])-t['y']) for t in tokens]
    ms=[j for j,t in enumerate(tokens) if t['mask']];aa=[j for j,t in enumerate(tokens) if t['aux']]
    base=sum(ce[j] for j in ms)/len(ms);grad=sum(g[j] for j in ms)/len(ms)
    if not aa:return base,grad
    answer=sum(ce[j] for j in aa)/len(aa);ag=sum(g[j] for j in aa)/len(aa)
    return (base+aux_weight*answer)/(1+aux_weight),(grad+aux_weight*ag)/(1+aux_weight)

def accumulated_token_formula(samples,theta,aux_weight,chunk,padding):
    # Separate derivation: distribute each row's w_i/b_i directly onto token CE.
    loss=gradient=0.
    for a in range(0,len(samples),chunk):
        micro=samples[a:a+chunk]
        width=max(len(tokens) for _,tokens in micro)+padding
        for row_scale,tokens in micro:
            padded=tokens+[dict(x=1000.,offset=1000.,y=0,mask=False,aux=False,stop=False)]*(width-len(tokens))
            count=sum(t['mask'] for t in padded);answers=sum(t['aux'] for t in padded)
            lam=aux_weight if answers else 0.
            cs=[]
            for t in padded:
                c=(float(t['mask'])/count+(lam*float(t['aux'])/answers if answers else 0))/(1+lam)
                cs.append(c);z=theta*t['x']+t['offset']
                loss+=float(row_scale)*c*(softplus(z)-t['y']*z)
                gradient+=float(row_scale)*c*t['x']*(sigmoid(z)-t['y'])
            assert abs(sum(cs)-1)<1e-12
    return loss,gradient

def orders(visits):
    queues=[]
    for i,(n,v) in enumerate(zip(TOY_ROWS,visits)):
        assert n<=v<=2*n and TOY_UPDATES<=v
        rng=random.Random(700+i);first=list(range(n));second=list(range(n));rng.shuffle(first);rng.shuffle(second)
        queues.append(first+second[:v-n])
    return queues

def toy_case(visits,name):
    s=TOY_UPDATES;qs=orders(visits);exposures=[[0]*n for n in TOY_ROWS]
    coefficient_mass=[[Fraction(0) for _ in range(n)] for n in TOY_ROWS]
    rows=[[make_row(p,r) for r in range(n)] for p,n in enumerate(TOY_ROWS)]
    steps=[];maxerr=fdmax=0.;wrong_gradient_errors=[]
    for t in range(s):
        samples=[];pool_sizes=[];expected_loss=expected_gradient=0.;theta=.37
        for p,(v,w,q) in enumerate(zip(visits,WEIGHTS,qs)):
            k=bi(v,t,s);assert k>=1
            chosen=q[(t*v)//s:((t+1)*v)//s];assert len(chosen)==k
            pool_sizes.append(k)
            assert sum((w/Fraction(k) for _ in chosen),Fraction())==w
            pl=pg=0.
            for r in chosen:
                exposures[p][r]+=1;coefficient_mass[p][r]+=w/k
                l,g=reference_row(rows[p][r],theta,.5);pl+=l;pg+=g
                samples.append((w/k,rows[p][r]))
            expected_loss+=float(w)*pl/k;expected_gradient+=float(w)*pg/k
        assert sum(WEIGHTS)==1
        for aux in [0.,.5]:
            ref_loss=sum(float(w)*reference_row(tokens,theta,aux)[0] for w,tokens in samples)
            ref_grad=sum(float(w)*reference_row(tokens,theta,aux)[1] for w,tokens in samples)
            eps=1e-6
            fd=(sum(float(w)*reference_row(tokens,theta+eps,aux)[0] for w,tokens in samples)-sum(float(w)*reference_row(tokens,theta-eps,aux)[0] for w,tokens in samples))/(2*eps)
            fdmax=max(fdmax,abs(fd-ref_grad));assert abs(fd-ref_grad)<1e-8
            for chunk in [1,3,9,10000]:
                for padding in [0,11]:
                    for ordered in [samples,sorted(samples,key=lambda x:len(x[1]),reverse=True)]:
                        loss,gradient=accumulated_token_formula(ordered,theta,aux,chunk,padding)
                        err=max(abs(loss-ref_loss),abs(gradient-ref_grad));maxerr=max(maxerr,err);assert err<1e-12
            # Stop annotations are diagnostics; changing only these must not add loss.
            nostop=[(w,[dict(tok,stop=False) for tok in tokens]) for w,tokens in samples]
            assert accumulated_token_formula(nostop,theta,aux,7,0)==accumulated_token_formula(samples,theta,aux,7,0)
        wrong=sum(reference_row(tokens,theta,.5)[1] for _,tokens in samples)/len(samples)
        wrong_gradient_errors.append(abs(wrong-expected_gradient))
        steps.append(dict(update=t+1,pool_row_counts=dict(zip(POOL_NAMES,pool_sizes)),total_rows=len(samples),desired_pool_coefficient_mass={p:str(w) for p,w in zip(POOL_NAMES,WEIGHTS)},wrong_global_mean_pool_mass={p:k/len(samples) for p,k in zip(POOL_NAMES,pool_sizes)},objective=expected_loss,analytic_gradient=expected_gradient,wrong_global_row_mean_gradient=wrong))
    assert max(wrong_gradient_errors)>1e-4
    ledgers={}
    for p,(n,v,q,w) in enumerate(zip(TOY_ROWS,visits,qs,WEIGHTS)):
        assert len(q)==v and set(q[:n])==set(range(n)) and len(set(q[:n]))==n
        assert sum(bi(v,t,s) for t in range(s))==v
        assert min(exposures[p])>=1 and max(exposures[p])<=2
        if v==n:assert set(exposures[p])=={1}
        assert sum(coefficient_mass[p],Fraction())==s*w
        # Resume cursor/exposure arithmetic only, NOT Adam/checkpoint recovery.
        k=2;cursor=(k*v)//s
        resumed=q[:cursor]+[r for t in range(k,s) for r in q[(t*v)//s:((t+1)*v)//s]];assert resumed==q
        ledgers[POOL_NAMES[p]]=dict(selected_rows=n,total_visits=v,exposure_histogram=dict(Counter(exposures[p])),cursor_after_toy_update2=cursor,cumulative_pool_weight=str(sum(coefficient_mass[p],Fraction())),row_cumulative_coefficient_min=str(min(coefficient_mass[p])),row_cumulative_coefficient_max=str(max(coefficient_mass[p])),expected_uniform_row_coefficient=str(s*w/n))
    return dict(name=name,toy_only=True,actual_student_recipe=False,updates=s,visits=visits,steps=steps,pool_ledgers=ledgers,max_loss_or_analytic_gradient_accumulation_error=maxerr,max_central_difference_gradient_error=fdmax,max_wrong_global_row_mean_gradient_error=max(wrong_gradient_errors),no_optimizer_or_model_instantiated=True,resume_check_scope='integer cursor and row exposure only; no real optimizer/state recovery implemented')

def main():
    if (HERE/'report.json').exists():raise FileExistsError('immutable review output already exists')
    original_audit=ROOT/'out/balanced-course-training-20261203/current-finite-quota-feasibility-audit-v1/audit.json'
    audit=json.loads(original_audit.read_text(encoding='utf8'));actual={}
    for pool,r in audit['pools'].items():
        path=ROOT/r['path'];h=hashlib.sha256();n=chars=0
        with path.open('rb') as stream:
            for raw in stream:
                h.update(raw);row=json.loads(raw.decode('utf-8-sig'));n+=1;chars+=sum(len(m['content']) for m in row['messages'])
        assert h.hexdigest()==r['sha256'] and n==r['actual_rows'] and chars==r['actual_message_characters']
        q=r['quota_per_update_at_batch200'];actual[pool]=dict(rows=n,message_characters=chars,sha256=h.hexdigest(),quota=q,allowed_steps=[(n+q-1)//q,2*n//q])
    assert max(r['allowed_steps'][0] for r in actual.values())>min(r['allowed_steps'][1] for r in actual.values())
    current={}
    archived=json.loads((ROOT/'out/balanced-course-training-20261203/student-semantic-numeric-v1/source-sha256.json').read_text())
    for name in ['scripts/train_comprehensive_course.py','scripts/pack_balanced_course.py','scripts/course_content_budget.py','scripts/test_train_comprehensive_course.py','scripts/test_pack_balanced_course.py','tools/torch_gpt.py']:
        h=sha(ROOT/name);assert h==archived[name];current[name]=h
    one=toy_case(TOY_ROWS,'all_toy_rows_exactly_one_visit')
    partial=toy_case([n+n//2 for n in TOY_ROWS],'explicit_partial_second_pass')
    assert any(bi(2,t,3)==0 for t in range(3))
    # Known original student count, independent arithmetic; no checkpoint migration/load.
    assert 12*9*384**2+4*9*384+2*384+2*4161*384+1024*384==19528704
    sys.dont_write_bytecode=True;os.environ['PYTHONDONTWRITEBYTECODE']='1'
    temp=HERE/'test-tmp';temp.mkdir(exist_ok=False);tempfile.tempdir=str(temp)
    sys.path.insert(0,str(ROOT/'scripts'))
    import test_train_comprehensive_course as tc,test_pack_balanced_course as pc
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(tc.ContractTests),unittest.defaultTestLoader.loadTestsFromTestCase(pc.PackageTests)])
    with (HERE/'existing-contract-tests.log').open('x',encoding='utf8') as log:
        result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
    assert result.wasSuccessful()
    report=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),scope='read-only scheduling design review; no formal recipe selected or approved',original_audit_sha256=sha(original_audit),independently_streamed_actual_three_pool_inventory=actual,current_sources_match_archived_actual_CPU_numeric_24_test_snapshot=current,old24_test_run_is_historical_not_rerun=True,fresh_existing_contract_tests=dict(run=result.testsRun,skipped=len(result.skipped),passed=True,numerical_torch_tests_not_rerun=True),toy_one_pass=one,toy_partial_second_pass=partial,zero_sample_counterexample=dict(visits=2,updates=3,b=[bi(2,t,3) for t in range(3)]),not_a_model_eval=True,formal_S_not_selected=True,production_code_modified=False,student_or_teacher_model_loaded=False,student_checkpoint_migrated=False,training_ready=False,deployment=False)
    write(HERE/'report.json',report)
    write(HERE/'source-sha256.json',dict(current_sources=current,audit_code_sha256=sha(Path(__file__)),report_sha256=sha(HERE/'report.json'),existing_test_log_sha256=sha(HERE/'existing-contract-tests.log')))
    print(json.dumps(dict(report_sha256=sha(HERE/'report.json'),fresh_contract_tests=result.testsRun,one_pass_max_gradient_error=one['max_loss_or_analytic_gradient_accumulation_error'],finite_difference_max_error=one['max_central_difference_gradient_error'],source_inventory=actual),ensure_ascii=False))

if __name__=='__main__':main()
