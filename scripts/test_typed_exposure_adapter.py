"""Actual private-core update/Adam checks; not student competence evidence."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from typed_exposure_schedule import MODE,make_plan,shuffled_batches
from typed_exposure_adapter import install


@unittest.skipUnless(importlib.util.find_spec('torch') and os.environ.get('TINYGPT_TYPED_CORE_DIR'),'requires Torch and TINYGPT_TYPED_CORE_DIR private snapshot; remote CPU must run it')
class TypedCoreTests(unittest.TestCase):
    def test_actual_core_updates_match_independent_adam_and_commit_ledger(self):
        import torch
        private=Path(os.environ['TINYGPT_TYPED_CORE_DIR']).resolve()
        sys.path.insert(0,str(private));sys.path.insert(0,str(private.parent/'tools'))
        import train_comprehensive_course as core
        from test_balanced_pool_mean import numerical_fixture
        from torch_gpt import GPT
        torch.set_num_threads(1);torch.manual_seed(131)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);cfg,vocab,corpora,unused,unused2=numerical_fixture(root)
            n={k:len(c) for k,c in corpora.items()};weights={k:q/200 for k,q in core.BASE_QUOTAS.items()}
            policies={k:dict(kind='language',passes=2,ceiling=4) if k in ('essay','dialogue') else dict(kind='memory',passes=3,ceiling=5) if k=='poetry' else dict(kind='rule',passes=1,ceiling=2) for k in n}
            prior={k:bytes([2 if i%3==0 else 1 for i in range(count)]) for k,count in n.items()}
            plan=make_plan(n,weights,policies,prior,8)
            initial=GPT(cfg);ref=copy.deepcopy(initial);opt=torch.optim.Adam(ref.parameters(),lr=.0001)
            # Independent order and explicit source means weighted across finite visits.
            expected_counts={k:bytearray(count) for k,count in n.items()}
            for samples in shuffled_batches(plan,55):
                samples.sort(key=lambda s:corpora[s[0]].length(s[1]));opt.zero_grad(set_to_none=True)
                x,y,mask,aux,stop=core.tensors(torch,corpora,samples,'cpu')
                obj,_=core.row_objective(torch,ref(x),y,mask,aux,stop,.5)
                (obj*obj.new_tensor([plan['row_coefficients'][k] for k,i in samples])).sum().backward()
                torch.nn.utils.clip_grad_norm_(ref.parameters(),1.);opt.step()
                for k,i in samples:expected_counts[k][i]+=1
            args=SimpleNamespace(mode=MODE,device='cpu',seed=55,lr=.0001,batch=8,steps=plan['steps'],microbatch=3,answer_aux_weight=.5,log_every=50,save_every=1000)
            original_budget=core.budget_plan;out=root/'actual';out.mkdir()
            with install(core,n,weights,policies,prior,8):
                core.train(args,cfg,vocab,dict(weights=initial.flat()),corpora,dict(plan=plan),out)
            self.assertIs(core.budget_plan,original_budget)
            done=json.loads((out/'completed.json').read_text());meta=json.loads((out/'run.meta.json').read_text());actual=json.loads((out/done['checkpoint']).read_text())
            torch.testing.assert_close(torch.tensor(actual['weights']),torch.tensor(ref.flat()),rtol=5e-4,atol=1e-6)
            self.assertEqual(meta['status'],'finished');self.assertTrue(meta['finished_at'])
            for key in n:
                self.assertEqual((out/(key+'.exposure.u8')).read_bytes(),bytes(expected_counts[key]))
                self.assertEqual((out/(key+'.cumulative-exposure.u8')).read_bytes(),bytes(a+b for a,b in zip(prior[key],expected_counts[key])))
                self.assertAlmostEqual(meta['pool_statistics'][key]['objective_coefficient_sum']/plan['steps'],weights[key])


if __name__=='__main__':unittest.main()
