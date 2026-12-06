"""CPU recipe tests; NOT_A_MODEL_EVAL and no formal training permission."""
import array
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import train_comprehensive_course as t

MODE='fixed-pool-mean-v2'

class ScheduleTests(unittest.TestCase):
    def test_inventory_batch_and_finite_tail_have_no_quota_constraint(self):
        n=dict(zip(t.BASE_QUOTAS,[5,7,11,13,17,19,67,101,23,29]))
        plan=t.budget_plan(n,None,4,mode=MODE)
        self.assertEqual(plan['batch'],78)
        self.assertEqual(list(plan['quotas'].values()),[2,2,3,4,5,5,17,26,6,8])
        self.assertEqual(plan['feasible_steps'],[1,5])
        self.assertEqual(sum(x['visits'] for x in plan['pools'].values()),312)
        self.assertFalse(plan['resume_supported'])
        for pool in n:
            q=t.FiniteQueue(n[pool],plan['pools'][pool]['visits'],9)
            self.assertEqual(q.order,t.FiniteQueue(n[pool],plan['pools'][pool]['visits'],9).order)
            self.assertEqual(set(q.order[:n[pool]]),set(range(n[pool])))
            self.assertTrue(all(1<=q.order.count(i)<=2 for i in range(n[pool])))
            self.assertAlmostEqual(plan['row_coefficients'][pool]*plan['quotas'][pool],t.BASE_QUOTAS[pool]/200)
        for steps in [0,6,True,1.5]:
            with self.assertRaises(ValueError):t.budget_plan(n,None,steps,mode=MODE)
        with self.assertRaises(ValueError):t.budget_plan(n,200,4,mode=MODE)
        bad=dict(n,essay=0)
        with self.assertRaises(ValueError):t.budget_plan(bad,None,4,mode=MODE)
        edge=t.budget_plan({k:1001 for k in n},None,1000,mode=MODE)
        self.assertEqual(edge['pools']['essay']['second_pass_rows'],999)
        self.assertEqual(edge['pools']['essay']['epochs'],2000/1001)
        unresolved=t.budget_plan(n,None,None,mode=MODE)
        self.assertIsNone(unresolved['batch'])
        self.assertIsNone(unresolved['quotas']['essay'])
        self.assertEqual(t.budget_plan({k:v*3 for k,v in t.BASE_QUOTAS.items()},200,4)['feasible_steps'],[3,6])

    def test_actual_source_weighted_replay_differs_from_row_share(self):
        plan=t.budget_plan(dict(zip(t.BASE_QUOTAS,[5,7,11,13,17,19,67,101,23,29])),None,4,mode=MODE)
        corpora={};queues={}
        for j,(k,n) in enumerate(zip(t.BASE_QUOTAS,[5,7,11,13,17,19,67,101,23,29])):
            c=SimpleNamespace(source_table=[dict(sha256=str(j)*64,replay_class='old' if j<3 else 'new')],
                source_indices=array.array('I',[0]*n))
            corpora[k]=c;q=t.FiniteQueue(n,plan['pools'][k]['visits'],j)
            for i in q.order:q.exposure[i]+=1
            queues[k]=q
        r=t.replay_accounting(corpora,queues,plan)
        self.assertAlmostEqual(r['weighted_old_replay_share'],.42)
        self.assertAlmostEqual(r['raw_old_visit_share'],28/312)
        self.assertAlmostEqual(r['total_objective_coefficient_mass'],4)
        self.assertEqual(r['source_sha256'][str(0)*64]['unique_selected_rows'],5)
        corpora['essay'].source_table[0]['replay_class']='unknown'
        r=t.replay_accounting(corpora,queues,plan)
        self.assertIsNone(r['weighted_old_replay_share'])
        self.assertGreater(r['unknown_objective_coefficient_mass'],0)
        with self.assertRaisesRegex(ValueError,'provenance'):t.require_replay_provenance(corpora)



class PackageModeTests(unittest.TestCase):
    def test_real_packager_and_trainer_plan_bind_source_sha_not_replay_ratio(self):
        import subprocess
        import pack_balanced_course as p
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);persona=dict(name='甲',city='乙',grade='一年级',father='丙')
            (root/'persona.json').write_text(json.dumps(persona),encoding='utf8')
            (root/'vocab.json').write_text(json.dumps('问答：\n'),encoding='utf8')
            cfg0=dict(dim=2,layers=1,heads=1,context=128,vocab_size=6,gelu=True)
            (root/'init.json').write_text(json.dumps(dict(config=cfg0,vocabulary='问答：\n',weights=[0.]*t.parameter_count(cfg0))),encoding='utf8')
            cfg=dict(training_mode=MODE,context=2048,pools={},replay_ratio=.99)
            for field,name in [('persona','persona.json'),('vocab','vocab.json'),('student_init','init.json')]:
                path=root/name;cfg[field]=dict(path=str(path),sha256=t.sha(path))
            for j,k in enumerate(t.BASE_QUOTAS):
                path=root/(k+'.source.jsonl')
                rr=[dict(id=str(i),source_document_id='doc-'+k,fact_id=k+str(i%2),
                    messages=[dict(role='user',content=k+str(i)+'？'),dict(role='assistant',content='答复。')]) for i in range(j+2)]
                path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rr),encoding='utf8')
                cfg['pools'][k]=[dict(path=str(path),sha256=t.sha(path),replay_class='old' if j<3 else 'new')]
            ip=root/'inputs.json';ip.write_text(json.dumps(cfg),encoding='utf8');out=root/'packed'
            result=subprocess.run([sys.executable,p.__file__,'--inputs',str(ip),'--out',str(out),'--steps','2'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            manifest=json.loads((out/'manifest.candidate.json').read_text(encoding='utf8'))
            self.assertEqual(manifest['schema'],'balanced-course-package-v2');self.assertIs(manifest['gates_passed'],False)
            self.assertEqual(manifest['plan']['batch'],35);self.assertTrue(manifest['replay_provenance_complete'])
            vocab=json.loads((out/'vocabulary.json').read_text(encoding='utf8'));prefix=t.persona_prefix(persona)
            encoder={c:i+2 for i,c in enumerate(vocab)};corpora={};ids=set()
            for k in t.BASE_QUOTAS:
                corpora[k]=t.Corpus(out/(k+'.jsonl'),encoder,prefix,2048,ids,source_registry=manifest['source_registry'])
            t.require_replay_provenance(corpora)
            queues={k:t.FiniteQueue(len(c),manifest['plan']['pools'][k]['visits'],1) for k,c in corpora.items()}
            for q in queues.values():
                for i in q.order:q.exposure[i]+=1
            accounting=t.replay_accounting(corpora,queues,manifest['plan'])
            self.assertAlmostEqual(accounting['weighted_old_replay_share'],.42)
            self.assertNotEqual(accounting['raw_old_visit_share'],.42)
            self.assertNotEqual(accounting['weighted_old_replay_share'],manifest['replay_ratio'])
            current_cfg=dict(cfg0,vocab_size=len(vocab)+2,context=2048)
            migrated=root/'migrated.json';migrated.write_text(json.dumps(dict(config=current_cfg,vocabulary=vocab,weights=[0.]*t.parameter_count(current_cfg))),encoding='utf8')
            base=['trainer','--manifest',str(out/'manifest.candidate.json'),'--init',str(migrated),'--persona',str(root/'persona.json'),'--steps','2']
            with patch.object(sys,'argv',base+['--out',str(root/'plan'),'--plan-only']):t.main()
            frozen=json.loads((root/'plan/frozen.json').read_text(encoding='utf8'))
            self.assertFalse(frozen['resume_supported']);self.assertEqual(frozen['plan']['batch'],35)
            with patch.object(sys,'argv',base+['--out',str(root/'rejected')]):
                with self.assertRaisesRegex(ValueError,'formal training gate'):t.main()
            with patch.object(sys,'argv',base+['--out',str(root/'resume'),'--resume','old.json']):
                with self.assertRaisesRegex(ValueError,'resume_supported=false'):t.main()
            with patch.object(sys,'argv',base+['--out',str(root/'mismatch'),'--mode',t.LEGACY_MODE,'--plan-only']):
                with self.assertRaisesRegex(ValueError,'mode mismatch'):t.main()
            # Same source bytes cannot acquire contradictory old/new status.
            shared=cfg['pools']['essay'][0];cfg['pools']['dialogue']=[dict(shared,replay_class='new')]
            ip.write_text(json.dumps(cfg),encoding='utf8')
            conflict=subprocess.run([sys.executable,p.__file__,'--inputs',str(ip),'--out',str(root/'conflict'),'--steps','2'],capture_output=True,text=True)
            self.assertNotEqual(conflict.returncode,0);self.assertIn('conflicting replay',conflict.stderr)


def numerical_fixture(root):
    persona=dict(name='甲',city='乙',grade='一年级',father='丙');prefix=t.persona_prefix(persona)
    records={};text=prefix+'问：答：\n'
    for j,(k,n) in enumerate(zip(t.BASE_QUOTAS,[2,3,4,5,6,7,8,9,3,5])):
        rr=[]
        for i in range(n):
            answer=['是','无法确定','有三本书'][i%3]
            row=dict(id=k+str(i),source_document_id='doc-'+k+str(i%2),fact_id='fact-'+k+str(i%3),
                messages=[dict(role='user',content='问题'+str(j)+str(i)+'啊'*(i%4)),dict(role='assistant',content=answer)])
            if i%3!=2:row['answer_spans']=[dict(message_index=1,start=0,end=len(answer))]
            rr.append(row);text+=''.join(m['content'] for m in row['messages'])
        records[k]=rr
    vocab=''.join(sorted(set(text)));enc={c:i+2 for i,c in enumerate(vocab)};corpora={};ids=set()
    for j,(k,rr) in enumerate(records.items()):
        path=root/(k+'.jsonl');path.write_text(''.join(json.dumps(r)+'\n' for r in rr),encoding='utf8')
        c=t.Corpus(path,enc,prefix,128,ids)
        c.source_table=[dict(sha256=t.sha(path),replay_class='old' if j<3 else 'new')]
        c.source_indices=array.array('I',[0]*len(c));corpora[k]=c
    plan=t.budget_plan({k:len(c) for k,c in corpora.items()},None,2,mode=MODE)
    samples=[(k,i) for k,c in corpora.items() for i in t.FiniteQueue(len(c),plan['pools'][k]['visits'],17+list(corpora).index(k)).order[:plan['quotas'][k]]]
    samples.sort(key=lambda s:corpora[s[0]].length(s[1]))
    cfg=dict(dim=4,layers=1,heads=2,context=128,vocab_size=len(vocab)+2,gelu=True)
    return cfg,vocab,corpora,plan,samples


def independent_objective(torch,model,corpora,samples,plan,aux_weight=.5):
    # Independent logsumexp/gather and explicit per-pool means, no production loss helper.
    total=0
    for k in t.BASE_QUOTAS:
        chosen=[s for s in samples if s[0]==k]
        x,y,mask,aux,stop=t.tensors(torch,corpora,chosen,'cpu');logits=model(x)
        ce=logits.logsumexp(-1)-logits.gather(-1,y.unsqueeze(-1)).squeeze(-1)
        row=[]
        for j in range(len(chosen)):
            base=ce[j][mask[j]].mean()
            row.append((base+aux_weight*ce[j][aux[j]].mean())/(1+aux_weight) if aux[j].any() else base)
        total=total+(t.BASE_QUOTAS[k]/200)*torch.stack(row).mean()
    return total


@unittest.skipUnless(importlib.util.find_spec('torch'),'torch not installed')
class PoolMeanNumericalTests(unittest.TestCase):
    def test_real_gpt_independent_pool_loss_padding_aux_and_microbatch_gradients(self):
        import torch
        sys.path.insert(0,str(Path(t.__file__).resolve().parents[1]/'tools'))
        from torch_gpt import GPT
        torch.set_num_threads(1);torch.manual_seed(47)
        with tempfile.TemporaryDirectory() as td:
            cfg,vocab,corpora,plan,samples=numerical_fixture(Path(td))
            reference=GPT(cfg).cpu().double();full=copy.deepcopy(reference);wrong=copy.deepcopy(reference)
            expected=independent_objective(torch,reference,corpora,samples,plan);expected.backward()
            def apply(model,chosen):
                x,y,mask,aux,stop=t.tensors(torch,corpora,chosen,'cpu')
                self.assertTrue(all(stop.sum(1)>=2)) # actual assistant newline plus final EOS
                objective,_=t.row_objective(torch,model(x),y,mask,aux,stop,.5)
                loss=t.weighted_objective(torch,objective,chosen,plan);loss.backward();return loss.item()
            self.assertAlmostEqual(apply(full,samples),expected.item(),places=11)
            for micro in [1,3,7,plan['batch']]:
                split=copy.deepcopy(wrong);actual=sum(apply(split,samples[a:a+micro]) for a in range(0,len(samples),micro))
                self.assertAlmostEqual(actual,expected.item(),places=11)
                for a,b in zip(reference.parameters(),split.parameters()):torch.testing.assert_close(a.grad,b.grad,rtol=2e-8,atol=2e-10)
            for a,b in zip(reference.parameters(),full.parameters()):torch.testing.assert_close(a.grad,b.grad,rtol=2e-8,atol=2e-10)
            x,y,mask,aux,stop=t.tensors(torch,corpora,samples,'cpu')
            rows,_=t.row_objective(torch,wrong(x),y,mask,aux,stop,.5);rows.mean().backward()
            self.assertGreater(max((a.grad-b.grad).abs().max().item() for a,b in zip(reference.parameters(),wrong.parameters())),1e-5)

    def test_actual_b_cpu_update_stop_snapshot_and_ledger_match_independent_adam(self):
        import torch
        sys.path.insert(0,str(Path(t.__file__).resolve().parents[1]/'tools'))
        from torch_gpt import GPT
        torch.set_num_threads(1);torch.manual_seed(29)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);cfg,vocab,corpora,plan,samples=numerical_fixture(root)
            initial=GPT(cfg).cpu();checkpoint=dict(weights=initial.flat());expected=copy.deepcopy(initial)
            optimizer=torch.optim.Adam(expected.parameters(),lr=.0001)
            independent_objective(torch,expected,corpora,samples,plan).backward()
            torch.nn.utils.clip_grad_norm_(expected.parameters(),1.,error_if_nonfinite=True);optimizer.step()
            out=root/'train';out.mkdir()
            for k,c in corpora.items():t.save_json(out/(k+'.row-ids.json'),c.row_ids)
            original_step=torch.optim.Adam.step;original_controller=t.StopController;controllers=[]
            def factory():
                ctrl=original_controller();controllers.append(ctrl);return ctrl
            def stopping_step(opt,*a,**kw):
                result=original_step(opt,*a,**kw);controllers[0].request(15);return result
            args=SimpleNamespace(mode=MODE,device='cpu',seed=17,lr=.0001,batch=None,steps=2,microbatch=3,answer_aux_weight=.5,log_every=1,save_every=1)
            with patch.object(t,'StopController',side_effect=factory),patch.object(torch.optim.Adam,'step',stopping_step):
                t.train(args,cfg,vocab,checkpoint,corpora,dict(plan=plan),out)
            meta=json.loads((out/'run.meta.json').read_text(encoding='utf8'))
            self.assertEqual(meta['steps'],1);self.assertEqual(meta['status'],'stopped');self.assertFalse(meta['unsafe_partial_update'])
            self.assertFalse(meta['resume_supported']);self.assertEqual(meta['checkpoint_steps'],1)
            self.assertEqual(sum(s['visits'] for s in meta['exposure'].values()),plan['batch'])
            proof=meta['last_complete_checkpoint'];saved=json.loads(Path(proof['path']).read_text(encoding='utf8'))
            torch.testing.assert_close(torch.tensor(saved['weights']),torch.tensor(expected.flat()),rtol=3e-4,atol=5e-7)
            for k,c in corpora.items():
                ledger=list((out/(k+'.exposure.u8')).read_bytes());want=[samples.count((k,i)) for i in range(len(c))]
                self.assertEqual(ledger,want)
                self.assertAlmostEqual(meta['pool_statistics'][k]['objective_coefficient_sum'],t.BASE_QUOTAS[k]/200)
                doc=json.loads((out/(k+'.origin-exposure.json')).read_text(encoding='utf8'))
                self.assertAlmostEqual(sum(doc['document_objective_coefficient_mass'].values()),t.BASE_QUOTAS[k]/200)
            self.assertAlmostEqual(meta['actual_replay_accounting']['weighted_old_replay_share'],.42)
            self.assertTrue((out/'course.step1.json').exists());self.assertIn('stopped_at',meta)
            self.assertFalse((out/'completed.json').exists())

if __name__=='__main__':unittest.main()
