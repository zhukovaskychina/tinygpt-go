import copy
import importlib.util
import math
import os
from pathlib import Path
import sys
import tempfile
import unittest

from complete_pass_schedule import MODE, make_plan, shuffled_batches


class ScheduleTests(unittest.TestCase):
    def test_real_inventory_full_pass_tail_and_fixed_source_mass(self):
        import json
        p=Path(os.environ.get('TINYGPT_BASELINE_MANIFEST',str(Path(__file__).resolve().parents[1]/'out/elementary-context8k-20261204-v1/package/manifest.training.json')))
        m=json.loads(p.read_text(encoding='utf8'));n={k:v['rows'] for k,v in m['pools'].items()}
        plan=make_plan(n,m['component_weights'],128)
        self.assertEqual(plan['steps'],4270)
        self.assertEqual(plan['total_rows'],546544)
        self.assertEqual(plan['last_batch_rows'],112)
        for k,v in n.items():
            self.assertEqual(plan['pools'][k]['visits'],v)
            self.assertAlmostEqual(plan['row_coefficients'][k]*v/4270,m['component_weights'][k])

    def test_rare_source_does_not_limit_updates_and_no_replacement(self):
        n={'a':130,'b':2,'c':1};w={'a':.2,'b':.3,'c':.5}
        plan=make_plan(n,w,8);batches=list(shuffled_batches(n,8,71))
        self.assertEqual(len(batches),17);self.assertEqual(len(batches[-1]),5)
        flat=[s for b in batches for s in b]
        self.assertEqual(len(set(flat)),133)
        self.assertEqual(set(flat),{(k,i) for k,v in n.items() for i in range(v)})
        self.assertEqual(batches,list(shuffled_batches(n,8,71)))
        self.assertNotEqual(batches,list(shuffled_batches(n,8,72)))
        self.assertEqual(plan['mode'],MODE)

    def test_rejects_invalid_or_silent_extra_steps(self):
        for n,w,b,s in [({'a':0},{'a':1},8,None),({'a':2},{'a':.5},8,None),
                         ({'a':2},{'b':1},8,None),({'a':2},{'a':1},0,None),
                         ({'a':2},{'a':1},1,3)]:
            with self.assertRaises(ValueError):make_plan(n,w,b,s)


@unittest.skipUnless(importlib.util.find_spec('torch'),'torch unavailable')
class NumericalTests(unittest.TestCase):
    def test_complete_train_updates_export_and_exact_exposure(self):
        import json
        from types import SimpleNamespace
        import torch
        import train_comprehensive_course as t
        from test_balanced_pool_mean import numerical_fixture
        sys.path.insert(0,str(Path(t.__file__).resolve().parents[1]/'tools'))
        from torch_gpt import GPT
        torch.set_num_threads(1);torch.manual_seed(71)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);cfg,vocab,corpora,unused,unused2=numerical_fixture(root)
            weights={k:v/200 for k,v in t.BASE_QUOTAS.items()}
            plan=make_plan({k:len(c) for k,c in corpora.items()},weights,8)
            initial=GPT(cfg);reference=copy.deepcopy(initial)
            opt=torch.optim.Adam(reference.parameters(),lr=.0001)
            for batch in shuffled_batches({k:len(c) for k,c in corpora.items()},8,17):
                batch.sort(key=lambda s:corpora[s[0]].length(s[1]));opt.zero_grad(set_to_none=True)
                x,y,mask,aux,stop=t.tensors(torch,corpora,batch,'cpu')
                obj,_=t.row_objective(torch,reference(x),y,mask,aux,stop,.5)
                (obj*obj.new_tensor([plan['row_coefficients'][k] for k,i in batch])).sum().backward()
                torch.nn.utils.clip_grad_norm_(reference.parameters(),1.);opt.step()
            output=root/'actual';output.mkdir()
            args=SimpleNamespace(mode=MODE,device='cpu',seed=17,lr=.0001,batch=8,steps=plan['steps'],microbatch=3,answer_aux_weight=.5,log_every=1,save_every=100)
            t.train(args,cfg,vocab,dict(weights=initial.flat()),corpora,dict(plan=plan),output)
            meta=json.loads((output/'run.meta.json').read_text());done=json.loads((output/'completed.json').read_text())
            self.assertEqual(meta['status'],'finished');self.assertEqual(meta['steps'],plan['steps']);self.assertTrue(meta['finished_at'])
            actual=json.loads((output/done['checkpoint']).read_text())
            torch.testing.assert_close(torch.tensor(actual['weights']),torch.tensor(reference.flat()),rtol=5e-4,atol=1e-6)
            for k,c in corpora.items():
                self.assertEqual((output/(k+'.exposure.u8')).read_bytes(),bytes([1])*len(c))
                self.assertAlmostEqual(meta['pool_statistics'][k]['objective_coefficient_sum']/plan['steps'],weights[k])
            self.assertTrue((output/'sample-order.u32pairs').exists())

    def test_tiny_gpt_epoch_gradient_matches_independent_source_means(self):
        import torch
        import train_comprehensive_course as t
        sys.path.insert(0,str(Path(t.__file__).resolve().parents[1]/'tools'))
        from torch_gpt import GPT
        torch.set_num_threads(1);torch.manual_seed(123)
        persona=dict(name='甲',city='乙',grade='一年级',father='丙');prefix=t.persona_prefix(persona)
        rr={k:[dict(id=k+str(i),messages=[dict(role='user',content='问'+str(i)+'啊'*i),dict(role='assistant',content=['是','无法确定','三本书'][i%3])],answer_spans=[dict(message_index=1,start=0,end=len(['是','无法确定','三本书'][i%3]))]) for i in range(n)] for k,n in [('a',2),('b',5),('c',10)]}
        vocab=''.join(sorted(set(prefix+'问：答：\n'+''.join(m['content'] for rs in rr.values() for r in rs for m in r['messages']))))
        encoder={c:i+2 for i,c in enumerate(vocab)};weights={'a':.2,'b':.3,'c':.5}
        with tempfile.TemporaryDirectory() as td:
            import json
            corpora={};ids=set()
            for k,rs in rr.items():
                p=Path(td)/(k+'.jsonl');p.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rs),encoding='utf8')
                corpora[k]=t.Corpus(p,encoder,prefix,128,ids)
            plan=make_plan({k:len(c) for k,c in corpora.items()},weights,8)
            model=GPT(dict(dim=4,layers=1,heads=2,context=128,vocab_size=len(vocab)+2,gelu=True)).double()
            reference=copy.deepcopy(model);expected=0
            for k,c in corpora.items():
                losses=[]
                for i in range(len(c)):
                    x,y,mask,aux,stop=t.tensors(torch,corpora,[(k,i)],'cpu');logits=reference(x)
                    ce=logits.logsumexp(-1)-logits.gather(-1,y.unsqueeze(-1)).squeeze(-1)
                    losses.append((ce[mask].mean()+.5*ce[aux].mean())/1.5)
                expected=expected+weights[k]*torch.stack(losses).mean()
            expected.backward()
            for micro in (1,3,8):
                actual=copy.deepcopy(model);value=0
                for batch in shuffled_batches({k:len(c) for k,c in corpora.items()},8,71):
                    batch.sort(key=lambda s:corpora[s[0]].length(s[1]))
                    for j in range(0,len(batch),micro):
                        chosen=batch[j:j+micro];x,y,mask,aux,stop=t.tensors(torch,corpora,chosen,'cpu')
                        objective,_=t.row_objective(torch,actual(x),y,mask,aux,stop,.5)
                        loss=(objective*objective.new_tensor([plan['row_coefficients'][k] for k,i in chosen])).sum()/plan['steps']
                        loss.backward();value+=loss.item()
                self.assertAlmostEqual(value,expected.item(),places=10)
                for a,b in zip(actual.parameters(),reference.parameters()):torch.testing.assert_close(a.grad,b.grad,rtol=2e-8,atol=2e-10)

if __name__=='__main__':unittest.main()
