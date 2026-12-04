"""Read-only CPU arithmetic supplement; NOT implementation of trainer B."""
from pathlib import Path
from collections import Counter,defaultdict
from fractions import Fraction
from datetime import datetime
import importlib.util,hashlib,json,math,random

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PREVIOUS=HERE.parent/'finite-quota-alternative-design-review-v1'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):
    with p.open('x',encoding='utf8') as f:json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def fixed(n,s):
    if type(n) is not int or type(s) is not int or n<1 or not 1<=s<=n:raise ValueError('positive integer S<=n required by proposed contract')
    b=(n+s-1)//s;v=s*b
    return b,v

def main():
    if (HERE/'report.json').exists():raise FileExistsError('frozen supplement already exists')
    previous=json.loads((PREVIOUS/'source-sha256.json').read_text(encoding='utf8'))
    assert sha(PREVIOUS/'audit_toy.py')==previous['audit_code_sha256']
    for p,h in previous['current_sources'].items():assert sha(ROOT/p)==h
    cases=0
    for n in range(1,1001):
        for s in range(1,n+1):
            b,v=fixed(n,s);extra=v-n;cases+=1
            assert n<=v<=2*n and 0<=extra<=s-1 and b>=1
            assert (extra==0)==(n%s==0)
            assert extra==(s-n%s)%s
            assert v<n+s and extra<n
    rejects=0
    for n,s in [(0,1),(1,0),(1,2),(-1,1),(3,-1),(True,1),(3,True),(3,1.0)]:
        try:fixed(n,s)
        except ValueError:rejects+=1
        else:raise AssertionError((n,s))
    # Reuse only the frozen pure scalar CE and its independent analytic gradient.
    spec=importlib.util.spec_from_file_location('prior_scalar_proof',PREVIOUS/'audit_toy.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    names=m.POOL_NAMES;weights=m.WEIGHTS;counts=m.TOY_ROWS;s=4
    queues=[];batches=[];visits=[];exposure=[[0]*n for n in counts]
    # Toy provenance: first three pools are replay; remaining sources are new.
    # All metadata here is invented solely for the accounting example.
    source_replay={f'toy-source-{i}':i<3 for i in range(10)}
    sources_per_row=[[f'toy-source-{i}']*n for i,n in enumerate(counts)]
    for i,n in enumerate(counts):
        b,v=fixed(n,s);batches.append(b);visits.append(v)
        first=list(range(n));second=list(range(n));rng=random.Random(900+i);rng.shuffle(first);rng.shuffle(second)
        queues.append(first+second[:v-n])
        assert len(set(queues[-1][:n]))==n and len(set(queues[-1][n:]))==v-n
    source_ledger=defaultdict(lambda:dict(visits=0,replay=False,weight=Fraction()))
    steps=[];maxerr=0.;fdmax=0.
    for t in range(s):
        samples=[];row_replay=0;weighted_replay=Fraction();theta=.37
        for i,(n,b,w) in enumerate(zip(counts,batches,weights)):
            selected=queues[i][t*b:(t+1)*b];assert len(selected)==b
            assert sum((w/b for _ in selected),Fraction())==w
            for r in selected:
                exposure[i][r]+=1;src=sources_per_row[i][r];is_replay=source_replay[src];c=w/b
                row_replay+=is_replay;weighted_replay+=c*is_replay
                d=source_ledger[src];d['visits']+=1;d['replay']=is_replay;d['weight']+=c
                samples.append((c,m.make_row(i,r)))
        for aux in [0.,.5]:
            loss=sum(float(w)*m.reference_row(tokens,theta,aux)[0] for w,tokens in samples)
            gradient=sum(float(w)*m.reference_row(tokens,theta,aux)[1] for w,tokens in samples)
            eps=1e-6;fd=(sum(float(w)*m.reference_row(tokens,theta+eps,aux)[0] for w,tokens in samples)-sum(float(w)*m.reference_row(tokens,theta-eps,aux)[0] for w,tokens in samples))/(2*eps)
            fdmax=max(fdmax,abs(fd-gradient));assert abs(fd-gradient)<1e-8
            for micro in [1,3,9,10000]:
                for ordered in [samples,sorted(samples,key=lambda p:len(p[1]),reverse=True)]:
                    got=m.accumulated_token_formula(ordered,theta,aux,micro,11)
                    e=max(abs(got[0]-loss),abs(got[1]-gradient));maxerr=max(maxerr,e);assert e<1e-12
        assert weighted_replay==Fraction(42,100)
        steps.append(dict(step=t+1,rows=sum(batches),replay_row_visits=row_replay,raw_row_replay_fraction=str(Fraction(row_replay,sum(batches))),weighted_replay_objective_coefficient_fraction=str(weighted_replay),pool_coefficient_mass={p:str(w) for p,w in zip(names,weights)}))
    ledgers={}
    for i,(p,n,b,v,w) in enumerate(zip(names,counts,batches,visits,weights)):
        assert set(exposure[i])<={1,2} and sum(exposure[i])==v
        coeff=[w/b*e for e in exposure[i]]
        assert sum(coeff,Fraction())==s*w
        ledgers[p]=dict(rows=n,fixed_samples_per_update=b,total_visits=v,extra_second_pass_rows=v-n,epochs=str(Fraction(v,n)),exposure_histogram=dict(Counter(exposure[i])),per_visit_coefficient=str(w/b),row_cumulative_coefficient_min=str(min(coeff)),row_cumulative_coefficient_max=str(max(coeff)))
    source_out={k:dict(visits=v['visits'],is_replay=v['replay'],cumulative_weight=str(v['weight']),mean_per_update_weight=str(v['weight']/s)) for k,v in source_ledger.items()}
    assert sum(v['weight'] for v in source_ledger.values())==s
    assert sum(v['weight'] for v in source_ledger.values() if v['replay'])/s==Fraction(42,100)
    # S<=n is deliberately stronger than the mathematical one-to-two condition.
    assert 2<=3*math.ceil(2/3)<=4
    sharp_b,sharp_v=fixed(1001,1000);assert (sharp_b,sharp_v)==(2,2000)
    report=dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),scope='CPU fixed-b arithmetic and minimal statistics review only, no trainer or resume implementation',exhaustive_valid_integer_cases=cases,invalid_contract_inputs_rejected=rejects,proof='V=S*ceil(n/S)=n+((-n) mod S); 0<=V-n<=S-1<n for 1<=S<=n; hence n<=V<2n',S_bound_is_sufficient_not_necessary=True,outside_proposed_contract_example=dict(n=2,S=3,b=1,V=3,mathematically_one_to_two=True,still_rejected_by_proposed_contract=True),non_small_second_pass_example=dict(n=1001,toy_S=1000,b=sharp_b,V=sharp_v,second_pass_rows=999,epochs='2000/1001',not_actual_recipe=True),toy_only=dict(selected_rows=counts,S=s,fixed_b=batches,V=visits,total_unique=sum(counts),total_visits=sum(visits),total_second_pass_rows=sum(visits)-sum(counts),steps=steps,pool_ledgers=ledgers,source_ledger=source_out),max_scalar_loss_or_gradient_accumulation_error=maxerr,max_central_difference_gradient_error=fdmax,current_sources_unchanged=previous['current_sources'],previous_scalar_proof_code_sha256=sha(PREVIOUS/'audit_toy.py'),no_model_no_optimizer_no_GPU=True,no_production_change_no_B_implementation=True,resume_implementation=False,formal_S_not_selected=True,user_selection_pending=True,training_ready=False,deployment=False)
    write(HERE/'report.json',report)
    write(HERE/'source-sha256.json',dict(production_sources=previous['current_sources'],supplement_code_sha256=sha(Path(__file__)),previous_proof_code_sha256=sha(PREVIOUS/'audit_toy.py'),report_sha256=sha(HERE/'report.json')))
    print(json.dumps(dict(report_sha256=sha(HERE/'report.json'),valid_cases=cases,invalid_rejected=rejects,fixed_b=batches,toy_visits=sum(visits),max_analytic_error=maxerr,max_fd_error=fdmax,weighted_replay='21/50',raw_replay=steps[0]['raw_row_replay_fraction']),ensure_ascii=False))

if __name__=='__main__':main()
