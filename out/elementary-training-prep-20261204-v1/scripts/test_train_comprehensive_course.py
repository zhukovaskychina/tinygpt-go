import importlib.util
import array
import copy
import math
import json
from pathlib import Path
import sys
import tempfile
from datetime import datetime
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import train_comprehensive_course as t


class ContractTests(unittest.TestCase):
    def test_task_markers_anywhere_in_any_turn_or_persona_are_rejected_before_tokenizing(self):
        persona=dict(name='甲',city='乙',grade='一年级',father='丙')
        base=dict(messages=[dict(role='user',content='你好。'),dict(role='assistant',content='你好。'),
                            dict(role='user',content='继续。'),dict(role='assistant',content='好的。')])
        class NeverEncode(dict):
            def __getitem__(self,char):raise AssertionError('invalid training text reached tokenizer')
        for marker in t.TASK_LABELS:
            for index in range(4):
                with self.subTest(marker=marker,message_index=index):
                    row=copy.deepcopy(base);row['messages'][index]['content']='这里引用“'+marker+'”这个字符串。'
                    with self.assertRaisesRegex(ValueError,'task marker'):
                        t.encode_dialog(row,NeverEncode(),t.persona_prefix(persona))
            contaminated=dict(persona,name='甲'+marker)
            with self.assertRaisesRegex(ValueError,'task marker'):t.persona_prefix(contaminated)
            with self.assertRaisesRegex(ValueError,'task marker'):
                t.encode_dialog(base,NeverEncode(),'普通前缀'+marker+'\n')

    def test_actual_encoded_text_is_marker_free_with_metadata_and_tool_protocol_preserved(self):
        persona=dict(name='甲',city='乙',grade='一年级',father='丙')
        tool='{"tool":"calculator","arguments":{"expression":"2+3"}}'
        row=dict(category='【工具】',task='【解题】',messages=[dict(role='user',content='请计算2+3。'),
                dict(role='assistant',content=tool),dict(role='user',content='继续解释。'),dict(role='assistant',content='结果是5。')])
        text=t.persona_prefix(persona)+'问：请计算2+3。\n答：'+tool+'\n问：继续解释。\n答：结果是5。\n'
        enc={c:i+2 for i,c in enumerate(sorted(set(text)))}; inverse={v:k for k,v in enc.items()}
        ids,mask,_,stops=t.encode_dialog(row,enc,t.persona_prefix(persona))
        decoded=''.join(inverse[i] for i in ids if i>=2)
        self.assertEqual(decoded,text)
        self.assertTrue(all(marker not in decoded for marker in t.TASK_LABELS))
        self.assertIn(tool,decoded);self.assertEqual(ids[-1],1)
        self.assertEqual([ids[i] for i in stops],[enc['\n'],enc['\n'],1])
        self.assertEqual(row['category'],'【工具】')

    def test_startup_import_failure_leaves_timezone_failure_meta(self):
        import builtins
        real_import=builtins.__import__
        def fail_torch(name,*args,**kwargs):
            if name=='torch':raise ModuleNotFoundError('injected missing torch startup dependency')
            return real_import(name,*args,**kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            with patch('builtins.__import__',side_effect=fail_torch):
                with self.assertRaises(ModuleNotFoundError):t.train(SimpleNamespace(device='cuda'),{},'',{},{},{},out)
            meta=json.loads((out/'run.meta.json').read_text(encoding='utf-8'))
            self.assertEqual(meta['status'],'failed');self.assertEqual(meta['steps'],0)
            self.assertIsNotNone(datetime.fromisoformat(meta['started_at']).utcoffset())
            self.assertIsNotNone(datetime.fromisoformat(meta['stopped_at']).utcoffset())
            self.assertFalse((out/'completed.json').exists())

    def test_stop_request_commits_whole_update_but_internal_interrupt_marks_unsafe(self):
        state={'weight':0,'step':0,'exposure':0};stop=t.StopController();boundary=t.UpdateBoundary()
        def optimize():state['weight']+=1;stop.request(15)
        def commit():state['step']+=1;state['exposure']+=200
        self.assertTrue(boundary.run(stop,lambda:None,optimize,commit))
        self.assertEqual(state,dict(weight=1,step=1,exposure=200))
        self.assertFalse(boundary.run(stop,lambda:None,optimize,commit))
        self.assertFalse(boundary.unsafe)
        stop=t.StopController()
        def partial_optimizer():state['weight']+=.5;raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):boundary.run(stop,lambda:None,partial_optimizer,commit)
        self.assertTrue(boundary.unsafe)
        self.assertEqual(state,dict(weight=1.5,step=1,exposure=200))

    def test_production_output_and_non_boolean_gate_are_refused(self):
        with self.assertRaises(ValueError):t.validate_output_directory(Path(t.__file__).resolve().parents[1]/'out')
        with tempfile.TemporaryDirectory() as tmp:
            existing=Path(tmp);(existing/'published.json').write_text('keep')
            with self.assertRaises(FileExistsError):t.validate_output_directory(existing)
            self.assertEqual((existing/'published.json').read_text(),'keep')
        cfg=dict(dim=384,layers=9,heads=12,gelu=True,context=2048,vocab_size=4161)
        for value in [False,1,'true',None]:
            with self.assertRaises(ValueError):t.validate_formal_gate({'gates_passed':value},40_000_000,cfg)
        t.validate_formal_gate({'gates_passed':True},40_000_000,cfg)

    def test_actual_migrated_student_semantic_budget_not_raw_or_teacher_size(self):
        cfg=dict(dim=384,layers=9,heads=12,gelu=True,context=2048,vocab_size=6002)
        with self.assertRaisesRegex(ValueError,'42671616'):
            t.validate_formal_gate({'gates_passed':True,'content_characters':90_000_000},40_000_000,cfg)
        t.validate_formal_gate({'gates_passed':True},42_671_616,cfg,21_335_808)
        with self.assertRaisesRegex(ValueError,'parameter count'):
            t.validate_formal_gate({'gates_passed':True},100_000_000,cfg,8_000_000_000)

    def test_plan_cli_records_actual_inventory_and_refuses_training_without_quality_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            persona=dict(name='甲',city='乙',grade='一年级',father='丙')
            (root/'persona.json').write_text(json.dumps(persona),encoding='utf-8')
            text=t.persona_prefix(persona)+'问：问题？\n答：答案。\n'
            vocab=''.join(sorted(set(text)))
            cfg=dict(dim=2,layers=1,heads=1,context=128,vocab_size=len(vocab)+2,gelu=True)
            checkpoint=dict(config=cfg,vocabulary=vocab,weights=[0.]*t.parameter_count(cfg))
            (root/'init.json').write_text(json.dumps(checkpoint),encoding='utf-8')
            pools={}
            for k,n in t.quotas(200).items():
                rows=[dict(id=f'{k}-{i}',messages=[dict(role='user',content='问题？'),dict(role='assistant',content='答案。')]) for i in range(n)]
                path=root/f'{k}.jsonl'; path.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
                pools[k]=dict(path=path.name,sha256=t.sha(path),rows=n)
            manifest=dict(pools=pools,content_characters=1200,gates_passed=False)
            (root/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
            base=['trainer','--manifest',str(root/'manifest.json'),'--init',str(root/'init.json'),
                  '--persona',str(root/'persona.json'),'--steps','1']
            with patch.object(sys,'argv',base+['--out',str(root/'plan'),'--plan-only']):t.main()
            frozen=json.loads((root/'plan/frozen.json').read_text(encoding='utf-8'))
            self.assertEqual(frozen['plan']['feasible_steps'],[1,2])
            self.assertEqual(frozen['content_characters'],1200)
            self.assertEqual(frozen['content_budget']['gate_semantic_content_characters'],6)
            def optional_numeric():raise unittest.SkipTest('simulated unavailable torch')
            with patch.object(sys,'argv',base+['--out',str(root/'verify'),'--verify-only']), patch.object(
                    unittest.defaultTestLoader,'discover',side_effect=lambda *a,**k:unittest.TestSuite([unittest.FunctionTestCase(optional_numeric)])):
                t.main()
            verified=json.loads((root/'verify/verification.json').read_text(encoding='utf-8'))
            self.assertFalse(verified['numerical_verification_complete'])
            self.assertFalse(verified['formal_training_authorized'])
            with patch.object(sys,'argv',base+['--out',str(root/'rejected')]):
                with self.assertRaisesRegex(ValueError,'formal training gate'):t.main()
            self.assertFalse((root/'rejected/run.meta.json').exists())

    def test_quota_and_budget_gate_both_min_and_max(self):
        self.assertEqual(list(t.quotas(200).values()), [40,24,20,24,24,12,24,16,8,8])
        inventory = {k: v * 3 for k,v in t.quotas(200).items()}
        self.assertEqual(t.budget_plan(inventory, 200, 4)['feasible_steps'], [3,6])
        for steps in [2,7]:
            with self.assertRaises(ValueError): t.budget_plan(inventory,200,steps)
        with self.assertRaises(ValueError): t.quotas(201)

    def test_finite_queue_all_rows_before_second_pass(self):
        q = t.FiniteQueue(11, 17, 7)
        self.assertEqual(set(q.order[:11]), set(range(11)))
        self.assertEqual(len(set(q.order[11:])), 6)
        self.assertEqual(q.order, t.FiniteQueue(11,17,7).order)
        self.assertTrue(all(1 <= q.order.count(i) <= 2 for i in range(11)))
        with self.assertRaises(ValueError): t.FiniteQueue(11,23,7)

    def test_go_dialog_encoding_and_explicit_spans(self):
        p = {'name':'甲','city':'乙','grade':'一年级','father':'丙'}
        row = {'messages':[{'role':'user','content':'我叫丁。'},
                           {'role':'assistant','content':'记住丁。'},
                           {'role':'user','content':'我叫什么？'},
                           {'role':'assistant','content':'丁。'}],
               'answer_spans':[{'message_index':3,'start':0,'end':1}]}
        text=t.persona_prefix(p)+'问：我叫丁。\n答：记住丁。\n问：我叫什么？\n答：丁。\n'
        enc={c:i+2 for i,c in enumerate(sorted(set(text)))}
        ids,mask,aux,stop=t.encode_dialog(row,enc,t.persona_prefix(p))
        inv={v:k for k,v in enc.items()}
        self.assertEqual(''.join(inv[i] for i in ids[1:-1]),text)
        self.assertEqual(''.join(inv[i] for i,m in zip(ids,mask) if m and i!=1),'记住丁。\n丁。\n')
        self.assertEqual(''.join(inv[ids[i]] for i in aux),'丁')
        self.assertEqual([ids[i] for i in stop],[enc['\n'],enc['\n'],1])
        row['messages'][0]['content']='【对话】我叫丁。'
        with self.assertRaises(ValueError):t.encode_dialog(row,enc,t.persona_prefix(p))


@unittest.skipUnless(importlib.util.find_spec('torch'), 'torch not installed')
class NumericalTests(unittest.TestCase):
    def test_formula_matches_real_torch_parameter_inventory(self):
        sys.path.insert(0,str(Path(t.__file__).resolve().parents[1]/'tools'))
        from torch_gpt import GPT
        for cfg in [dict(dim=8,layers=2,heads=2,context=32,vocab_size=11,gelu=True),
                    dict(dim=8,layers=2,heads=2,context=64,vocab_size=19,gelu=True)]:
            model=GPT(cfg)
            counted=sum(p.numel() for p in model.parameters())
            self.assertEqual(counted,t.parameter_count(cfg))
            self.assertEqual(t.student_budget(cfg,counted)['actual_student_parameters'],counted)

    def test_cuda_model_and_optimizer_startup_failures_are_all_recorded(self):
        import torch
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
        import torch_gpt
        cfg=dict(dim=2,layers=1,heads=1,context=4,vocab_size=4,gelu=True)
        checkpoint=dict(weights=[.01]*t.parameter_count(cfg))
        cases=[('cuda',patch.object(torch.cuda,'is_available',return_value=False)),
               ('cpu',patch.object(torch_gpt,'GPT',side_effect=MemoryError('model allocation failed'))),
               ('cpu',patch.object(torch.optim,'Adam',side_effect=RuntimeError('optimizer initialization failed')))]
        for device,injection in cases:
            with tempfile.TemporaryDirectory() as tmp:
                args=SimpleNamespace(device=device,seed=1,lr=.0001)
                with injection:
                    with self.assertRaises((RuntimeError,MemoryError)):t.train(args,cfg,'甲乙',checkpoint,{},{},Path(tmp))
                meta=json.loads((Path(tmp)/'run.meta.json').read_text(encoding='utf-8'))
                self.assertEqual(meta['status'],'failed');self.assertIn('stopped_at',meta)

    def test_actual_cpu_training_stops_after_committed_update_with_matching_snapshot(self):
        import torch
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
        from torch_gpt import GPT
        cfg=dict(dim=2,layers=1,heads=1,context=4,vocab_size=4,gelu=True)
        checkpoint=dict(weights=GPT(cfg).flat())
        class C:
            def __init__(self,k,n):
                self.ids=array.array('I',[0,2,3,1]*n);self.mask=bytearray([0,0,1,1]*n)
                self.aux=bytearray(4*n);self.stop=bytearray([0,0,0,1]*n)
                self.offsets=list(range(0,4*n+1,4));self.row_ids=[f'{k}-{i}' for i in range(n)]
                self.origins=self.row_ids;self.facts=self.row_ids
            def __len__(self):return len(self.row_ids)
            def length(self,i):return 3
        corpora={k:C(k,n) for k,n in t.quotas(200).items()}
        original_step=torch.optim.Adam.step; original_controller=t.StopController;controllers=[]
        def controller_factory():
            ctrl=original_controller();controllers.append(ctrl);return ctrl
        def stopping_step(optimizer,*args,**kwargs):
            result=original_step(optimizer,*args,**kwargs)
            controllers[0].request(15);return result
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            for k,c in corpora.items():t.save_json(out/f'{k}.row-ids.json',c.row_ids)
            args=SimpleNamespace(device='cpu',seed=1,lr=.0001,batch=200,steps=2,microbatch=200,
                                 answer_aux_weight=.5,log_every=1,save_every=10)
            with patch.object(t,'StopController',side_effect=controller_factory),patch.object(torch.optim.Adam,'step',stopping_step):
                t.train(args,cfg,'甲乙',checkpoint,corpora,{},out)
            meta=json.loads((out/'run.meta.json').read_text(encoding='utf-8'))
            self.assertEqual(meta['status'],'stopped');self.assertEqual(meta['steps'],1)
            self.assertEqual(meta['checkpoint_steps'],1);self.assertFalse(meta['unsafe_partial_update'])
            self.assertEqual(sum(x['visits'] for x in meta['exposure'].values()),200)
            cp=out/'course.stopped.step1.json';self.assertEqual(t.sha(cp),meta['last_complete_checkpoint']['sha256'])
            proof=json.loads(Path(str(cp)+'.meta.json').read_text(encoding='utf-8'))
            snap=out/proof['exposure_directory']
            self.assertEqual(sum(sum((snap/f'{k}.exposure.u8').read_bytes()) for k in corpora),200)
            self.assertFalse((out/'completed.json').exists())

    def test_tiny_gpt_microbatch_padding_preserves_parameter_gradient(self):
        import torch
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
        from torch_gpt import GPT
        torch.manual_seed(17)
        cfg=dict(dim=8,layers=1,heads=2,context=32,vocab_size=11,gelu=True)
        full=GPT(cfg).double(); split=copy.deepcopy(full)
        class C:
            ids=array.array('I',[0,2,3,4,1, 0,2,5,6,7,8,9,1, 0,3,4,5,6,1])
            mask=bytearray([0,0,1,1,1, 0,0,0,1,1,1,1,1, 0,0,0,1,1,1])
            aux=bytearray([0,0,1,0,0, 0,0,0,1,1,0,0,0, 0,0,0,0,0,0])
            stop=bytearray([0,0,0,0,1, 0,0,0,0,0,0,0,1, 0,0,0,0,0,1])
            offsets=[0,5,13,19]
            def length(self,i):return self.offsets[i+1]-self.offsets[i]-1
        corpora={'x':C()}; selected=[('x',i) for i in range(3)]
        def calculate(model,samples):
            x,y,mask,aux,stop=t.tensors(torch,corpora,samples,'cpu')
            rows,_=t.row_objective(torch,model(x),y,mask,aux,stop,.5)
            loss=rows.sum()/200; loss.backward(); return loss.item()
        a=calculate(full,selected)
        b=sum(calculate(split,[s]) for s in selected)
        self.assertAlmostEqual(a,b,places=12)
        for x,y in zip(full.parameters(),split.parameters()):
            torch.testing.assert_close(x.grad,y.grad,rtol=1e-9,atol=1e-11)

    def test_loss_and_microbatch_gradients_against_independent_manual_tensor(self):
        import torch
        torch.manual_seed(9)
        logits=torch.randn(3,5,7,dtype=torch.float64,requires_grad=True)
        target=torch.tensor([[1,2,3,4,5],[2,3,4,5,6],[3,4,5,6,0]])
        mask=torch.tensor([[1,1,0,0,0],[1,1,1,1,1],[0,1,1,0,0]],dtype=torch.bool)
        aux=torch.tensor([[0,1,0,0,0],[0,0,0,0,0],[0,1,1,0,0]],dtype=torch.bool)
        stop=torch.tensor([[0,1,0,0,0],[0,0,0,0,1],[0,0,1,0,0]],dtype=torch.bool)
        rows,_=t.row_objective(torch,logits,target,mask,aux,stop,.5)
        # Independent logsumexp/gather and explicit per-row formula.
        ce=logits.logsumexp(-1)-logits.gather(-1,target.unsqueeze(-1)).squeeze(-1)
        expected=torch.stack([(ce[0,0]+ce[0,1])/3+ce[0,1]/3,
                              ce[1].mean(),
                              (ce[2,1]+ce[2,2])/2])
        torch.testing.assert_close(rows,expected)
        full=torch.autograd.grad(rows.sum()/200,logits,retain_graph=True)[0]
        actual=torch.zeros_like(logits)
        for a,b in [(0,1),(1,3)]:
            r,_=t.row_objective(torch,logits[a:b],target[a:b],mask[a:b],aux[a:b],stop[a:b],.5)
            actual+=torch.autograd.grad(r.sum()/200,logits,retain_graph=True)[0]
        torch.testing.assert_close(actual,full,rtol=1e-12,atol=1e-12)


if __name__=='__main__': unittest.main()
