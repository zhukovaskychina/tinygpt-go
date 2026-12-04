import copy,math,sys,unittest
from pathlib import Path
import train_comprehensive_course as core
from train_source_components import configure

def fixture():
    old={c+'.old':.4/6 for c in ['math','reasoning','dialogue','essay','tools','cot']}
    new={'knowledge.new':.12,'math.new':.24,'essay.new':.24};weights={**old,**new}
    return {'curriculum_layout':'source-components-v1','component_weights':weights,'pools':{k:{'capability':k.rsplit('.',1)[0],'replay_class':k.rsplit('.',1)[1]} for k in weights}}
class Components(unittest.TestCase):
    def setUp(self):self.base=core.BASE_QUOTAS.copy();self.weights=core.POOL_WEIGHTS.copy()
    def tearDown(self):core.BASE_QUOTAS=self.base;core.POOL_WEIGHTS=self.weights
    def test_old_mass_fixed_at_every_update_without_resampling(self):
        m=fixture();configure(m);inventory={k:100+i*7 for i,k in enumerate(m['pools'])};p=core.budget_plan(inventory,None,53,core.POOL_MEAN_MODE)
        self.assertAlmostEqual(sum(p['quotas'][k]*p['row_coefficients'][k] for k in inventory if k.endswith('.old')),.4)
        for k,n in inventory.items():
            queue=core.FiniteQueue(n,p['quotas'][k]*53,17);counts=[0]*n
            for i in queue.order:counts[i]+=1
            self.assertGreaterEqual(min(counts),1);self.assertLessEqual(max(counts),2)
    def test_missing_capability_false_origin_and_wrong_weight_rejected(self):
        for mode in ('missing','origin','weight'):
            m=fixture()
            if mode=='missing':m['component_weights']['math.old']=m['component_weights'].pop('cot.old');m['pools'].pop('cot.old')
            elif mode=='origin':m['pools']['tools.old']['replay_class']='new'
            else:m['component_weights']['knowledge.new']-=.01;m['component_weights']['math.new']+=.01
            with self.assertRaises(ValueError):configure(m)
    def test_real_weighted_objective_and_gradient(self):
        try:import torch
        except ImportError:self.skipTest('torch unavailable on this host; run frozen tests in GPU environment')
        m=fixture();configure(m);inventory={k:100+i for i,k in enumerate(m['pools'])};p=core.budget_plan(inventory,None,50,core.POOL_MEAN_MODE)
        theta=torch.tensor(1.,requires_grad=True);samples=[];factors=[]
        for k,q in p['quotas'].items():
            samples.extend((k,i) for i in range(q));factors.extend([2. if k.endswith('.old') else 1.]*q)
        loss=core.weighted_objective(torch,theta*torch.tensor(factors),samples,p);loss.backward()
        self.assertAlmostEqual(loss.item(),1.4,places=5);self.assertAlmostEqual(theta.grad.item(),1.4,places=5)
if __name__=='__main__':unittest.main(verbosity=2)
