"""Independent actual model/Adam test for nonuniform source-unit coefficients."""
import copy,importlib.util,json,os,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace

@unittest.skipUnless(importlib.util.find_spec('torch') and os.environ.get('TINYGPT_TYPED_CORE_DIR'),'requires frozen private core and Torch; run remote CPU')
class LearningUnitCoreTest(unittest.TestCase):
    def test_batch32_real_updates_partial_tail_and_coefficient_ledgers(self):
        self.exercise_actual_updates(32)
    def test_actual_updates_and_all_ledgers_match_independent_weighted_adam(self):
        self.exercise_actual_updates(8)
    def exercise_actual_updates(self,batch):
        private=Path(os.environ['TINYGPT_TYPED_CORE_DIR']);sys.path[:0]=[str(private),str(private.parent/'tools')]
        import torch
        import train_comprehensive_course as core
        from test_balanced_pool_mean import numerical_fixture
        from typed_exposure_schedule import make_plan,shuffled_batches,MODE
        from typed_exposure_adapter import install
        from torch_gpt import GPT
        torch.set_num_threads(1);torch.manual_seed(131)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);cfg,vocab,corpora,_,_=numerical_fixture(root)
            n={k:len(c) for k,c in corpora.items()};weights={k:q/200 for k,q in core.BASE_QUOTAS.items()}
            policies={k:dict(kind='language',passes=2,ceiling=4) if k in ('essay','dialogue') else dict(kind='memory',passes=3,ceiling=5) if k=='poetry' else dict(kind='rule',passes=1,ceiling=2) for k in n}
            prior={k:bytes([2 if i%3==0 else 1 for i in range(count)]) for k,count in n.items()};plan=make_plan(n,weights,policies,prior,batch)
            self.assertGreater(plan['last_batch_rows'],0);self.assertLessEqual(plan['last_batch_rows'],batch)
            if batch==32:self.assertLess(plan['last_batch_rows'],batch)
            for k,c in corpora.items():
                eligible=plan['eligible_indices'][k];raw=[i+1 for i in eligible];total=sum(raw)
                c.objective_scales=[0.]*len(c)
                for i,r in zip(eligible,raw):c.objective_scales[i]=len(eligible)*r/total
            initial=GPT(cfg);ref=copy.deepcopy(initial);opt=torch.optim.Adam(ref.parameters(),lr=.0001)
            expected_counts={k:bytearray(count) for k,count in n.items()};mass={k:0. for k in n}
            for samples in shuffled_batches(plan,55):
                samples.sort(key=lambda s:corpora[s[0]].length(s[1]));opt.zero_grad(set_to_none=True)
                x,y,mask,aux,stop=core.tensors(torch,corpora,samples,'cpu');obj,_=core.row_objective(torch,ref(x),y,mask,aux,stop,.5)
                coefficients=[plan['steps']*weights[k]*corpora[k].objective_scales[i]/plan['pools'][k]['visits'] for k,i in samples]
                (obj*obj.new_tensor(coefficients)).sum().backward();torch.nn.utils.clip_grad_norm_(ref.parameters(),1.);opt.step()
                for (k,i),a in zip(samples,coefficients):expected_counts[k][i]+=1;mass[k]+=a
            args=SimpleNamespace(mode=MODE,device='cpu',seed=55,lr=.0001,batch=batch,steps=plan['steps'],microbatch=7 if batch==32 else 3,answer_aux_weight=.5,log_every=50,save_every=1000)
            out=root/'actual';out.mkdir()
            with install(core,n,weights,policies,prior,batch):core.train(args,cfg,vocab,dict(weights=initial.flat()),corpora,dict(plan=plan),out)
            done=json.loads((out/'completed.json').read_text());meta=json.loads((out/'run.meta.json').read_text());actual=json.loads((out/done['checkpoint']).read_text())
            torch.testing.assert_close(torch.tensor(actual['weights']),torch.tensor(ref.flat()),rtol=5e-4,atol=1e-6)
            self.assertEqual(meta['status'],'finished');self.assertTrue(meta['finished_at'])
            exposure=json.loads((out/'exposure.json').read_text())
            for k in n:
                self.assertEqual((out/(k+'.exposure.u8')).read_bytes(),bytes(expected_counts[k]))
                self.assertEqual((out/(k+'.cumulative-exposure.u8')).read_bytes(),bytes(a+b for a,b in zip(prior[k],expected_counts[k])))
                self.assertAlmostEqual(meta['pool_statistics'][k]['objective_coefficient_sum'],mass[k])
                self.assertAlmostEqual(exposure[k]['objective_coefficient_mass'],mass[k])
                self.assertAlmostEqual(mass[k]/plan['steps'],weights[k])
                origin=json.loads((out/(k+'.origin-exposure.json')).read_text())
                self.assertAlmostEqual(sum(origin['document_objective_coefficient_mass'].values()),mass[k])
                self.assertAlmostEqual(sum(origin['fact_objective_coefficient_mass'].values()),mass[k])

if __name__=='__main__':unittest.main()
