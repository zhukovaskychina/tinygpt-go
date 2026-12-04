import argparse
import copy
from contextlib import nullcontext
import json
from pathlib import Path
import random
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import teacher_queue_service as q


class QueueTests(unittest.TestCase):
    def setup_case(self,root):
        model=root/'teacher'/'model';model.mkdir(parents=True)
        (model.parent/'verified-model.json').write_text(json.dumps(dict(local_model_path=str(model))),encoding='utf-8')
        queue=root/'queue';(queue/'pending').mkdir(parents=True)
        return model,queue
    def enqueue(self,root,queue,identifier,mode='single',seed=41,**changes):
        source=root/(identifier+'.input.jsonl');source.write_text('{"id":"fake"}\n',encoding='utf-8')
        request=dict(id=identifier,mode=mode,input_path=str(source),input_sha256=q.sha(source),out_path=str(root/(identifier+'.output')),parameters=dict(batch=3,seed=seed))
        request.update(changes);(queue/'pending'/(identifier+'.json')).write_text(json.dumps(request),encoding='utf-8');return request
    def fake_runtime(self):
        state=dict(loads=0,seeds=[],calls=[],empty_cache=0)
        def seed(value):state['seeds'].append(value);state['rng']=random.Random(value)
        def empty():state['empty_cache']+=1
        def loader(model):
            state['loads']+=1;return SimpleNamespace(torch=SimpleNamespace(manual_seed=seed,cuda=SimpleNamespace(empty_cache=empty)),tokenizer=object(),model=object(),stop_requested=False)
        def worker(args=None,engine=None,service_context=None):
            engine.torch.manual_seed(args.seed)
            state['calls'].append(dict(args=args,engine_identity=id(engine),model_identity=id(engine.model),context=copy.deepcopy(service_context),sample=state['rng'].random()))
            print('fake_worker_seed='+str(args.seed),flush=True)
            if hasattr(args,'jobs'):
                args.out.write_text('fake raw\n',encoding='utf-8');meta=args.out.with_suffix(args.out.suffix+'.meta.json')
            else:args.out.mkdir();meta=args.out/'run.meta.json'
            meta.write_text(json.dumps(dict(status='complete',seed=args.seed,service=service_context)),encoding='utf-8')
        return state,loader,worker

    def test_two_modes_load_once_with_fresh_args_seeds_and_separate_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,queue=self.setup_case(root);state,loader,worker=self.fake_runtime()
            self.enqueue(root,queue,'a_single',seed=10);self.enqueue(root,queue,'b_step',mode='stepwise',seed=20)
            service=q.TeacherQueueService(model,queue,root,loader,dict(single=worker,stepwise=worker))
            meta=service.run(max_requests=2,install_signals=False)
            self.assertEqual(state['loads'],1);self.assertEqual(state['seeds'],[10,20]);self.assertEqual(meta['model_load_count'],1)
            a,b=state['calls'];self.assertIsNot(a['args'],b['args']);self.assertFalse(hasattr(b['args'],'jobs'));self.assertFalse(hasattr(a['args'],'trajectories'))
            self.assertEqual(a['model_identity'],b['model_identity']);self.assertEqual(a['engine_identity'],b['engine_identity'])
            self.assertEqual(a['sample'],random.Random(10).random());self.assertEqual(b['sample'],random.Random(20).random())
            self.assertEqual(a['context']['rng_policy'],'manual_seed_at_each_request');self.assertEqual(a['context']['model_instance_id'],b['context']['model_instance_id'])
            self.assertNotEqual(a['context']['request_id'],b['context']['request_id']);self.assertIn('prompt_contract.py',' '.join(a['context']['worker_snapshot_hashes']))
            self.assertEqual(len(list((queue/'done').glob('*.json'))),2);self.assertFalse((queue/'service.lock').exists());self.assertIsNone(service.engine)
            for identifier in ('a_single','b_step'):
                status=json.loads((queue/'requests'/identifier/'status.json').read_text());self.assertEqual(status['status'],'complete');self.assertIn('finished_at',status)
                self.assertIn('fake_worker_seed',(queue/'requests'/identifier/'worker.log').read_text())

    def test_recoverable_worker_failure_preserves_raw_and_next_seed_is_independent(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,queue=self.setup_case(root);state,loader,good=self.fake_runtime()
            self.enqueue(root,queue,'a_fail',seed=1);self.enqueue(root,queue,'b_ok',seed=2)
            def worker(args=None,engine=None,service_context=None):
                if args.seed==1:
                    engine.torch.manual_seed(args.seed);args.out.write_text('partial evidence',encoding='utf-8');raise ValueError('fake invalid record')
                good(args,engine,service_context)
            meta=q.TeacherQueueService(model,queue,root,loader,dict(single=worker,stepwise=worker)).run(2,False)
            self.assertEqual(state['loads'],1);self.assertEqual(state['seeds'],[1,2]);self.assertEqual(meta['requests_complete'],1);self.assertEqual(meta['requests_failed_or_stopped'],1)
            self.assertEqual((root/'a_fail.output').read_text(),'partial evidence');self.assertTrue((queue/'errors/a_fail.json').exists());self.assertTrue((queue/'done/b_ok.json').exists())

    def test_sha_escape_unknown_parameter_and_overwrite_are_rejected_without_worker(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,queue=self.setup_case(root);state,loader,worker=self.fake_runtime()
            self.enqueue(root,queue,'a_badsha',input_sha256='0'*64)
            self.enqueue(root,queue,'b_escape',out_path=str(root.parent/'escape.output'))
            self.enqueue(root,queue,'c_parameter',parameters=dict(batch=1,seed=1,system='hidden prompt'))
            self.enqueue(root,queue,'d_existing');(root/'d_existing.output').write_text('preserve',encoding='utf-8')
            meta=q.TeacherQueueService(model,queue,root,loader,dict(single=worker,stepwise=worker)).run(4,False)
            self.assertEqual(state['loads'],1);self.assertEqual(state['calls'],[]);self.assertEqual(meta['requests_failed_or_stopped'],4)
            self.assertEqual((root/'d_existing.output').read_text(),'preserve')

    def test_stop_sentinel_interrupts_resident_worker_at_its_batch_boundary(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,queue=self.setup_case(root);state,loader,good=self.fake_runtime()
            self.enqueue(root,queue,'a_stop');self.enqueue(root,queue,'b_not_started')
            def worker(args=None,engine=None,service_context=None):
                good(args,engine,service_context);(queue/'STOP').touch()
                deadline=time.monotonic()+2
                while not engine.stop_requested and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(engine.stop_requested)  # watcher acts while main is inside worker
            meta=q.TeacherQueueService(model,queue,root,loader,dict(single=worker,stepwise=worker)).run(2,False)
            self.assertEqual(meta['status'],'stopped');self.assertEqual(len(state['calls']),1);self.assertTrue((queue/'pending/b_not_started.json').exists())

    def test_exclusive_lock_and_startup_failure_are_traceable(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,queue=self.setup_case(root);state,loader,worker=self.fake_runtime()
            (queue/'service.lock').write_text('another live owner')
            with self.assertRaises(FileExistsError):q.TeacherQueueService(model,queue,root,loader,dict(single=worker,stepwise=worker)).run(1,False)
            self.assertEqual((queue/'service.lock').read_text(),'another live owner');(queue/'service.lock').unlink()
            def broken(_):raise RuntimeError('fake CUDA startup error')
            service=q.TeacherQueueService(model,queue,root,broken,dict(single=worker,stepwise=worker))
            with self.assertRaisesRegex(RuntimeError,'startup'):service.run(1,False)
            meta=json.loads((service.session/'service.meta.json').read_text());self.assertEqual(meta['status'],'failed');self.assertIn('finished_at',meta);self.assertFalse((queue/'service.lock').exists())

    def test_source_drift_stops_before_claiming_next_request(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,queue=self.setup_case(root);state,loader,good=self.fake_runtime()
            self.enqueue(root,queue,'a_first');self.enqueue(root,queue,'b_unclaimed')
            def worker(args=None,engine=None,service_context=None):
                good(args,engine,service_context)
                # Drift a task-local verified manifest, never shared repository code.
                (model.parent/'verified-model.json').write_text('{"changed":true}',encoding='utf-8')
            service=q.TeacherQueueService(model,queue,root,loader,dict(single=worker,stepwise=worker))
            meta=service.run(2,False);self.assertEqual(meta['status'],'failed')
            self.assertEqual(len(state['calls']),1);self.assertTrue((queue/'pending/b_unclaimed.json').exists());self.assertFalse((queue/'service.lock').exists())
            self.assertEqual(json.loads((queue/'requests/a_first/status.json').read_text())['error_type'],'SourceDriftError')

    def test_gpu_fatal_stops_queue_and_cleanup_error_still_releases_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,queue=self.setup_case(root);state,loader,worker=self.fake_runtime()
            self.enqueue(root,queue,'a_fatal');self.enqueue(root,queue,'b_pending')
            def fatal(args=None,engine=None,service_context=None):raise RuntimeError('CUDA error: illegal memory access')
            meta=q.TeacherQueueService(model,queue,root,loader,dict(single=fatal,stepwise=fatal)).run(2,False)
            self.assertEqual(meta['status'],'failed');self.assertTrue((queue/'pending/b_pending.json').exists());self.assertFalse((queue/'service.lock').exists())
            self.assertTrue(json.loads((queue/'requests/a_fatal/status.json').read_text())['gpu_fatal'])
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,queue=self.setup_case(root);state,loader,worker=self.fake_runtime();self.enqueue(root,queue,'one')
            def broken_cleanup_loader(path):
                engine=loader(path)
                def broken():raise RuntimeError('fake driver teardown error')
                engine.torch.cuda.empty_cache=broken;return engine
            meta=q.TeacherQueueService(model,queue,root,broken_cleanup_loader,dict(single=worker,stepwise=worker)).run(1,False)
            self.assertEqual(meta['status'],'failed');self.assertIn('release_error',meta);self.assertFalse((queue/'service.lock').exists());self.assertIn('finished_at',meta)

    def test_actual_single_and_stepwise_workers_reuse_engine_and_keep_only_local_history(self):
        self.check_actual_workers('qwen2')

    def test_qwen3_actual_workers_disable_thinking_and_bound_logits_without_changing_history(self):
        self.check_actual_workers('qwen3')

    def test_qwen35_actual_workers_reuse_single_rolling_and_native_stop_ids(self):
        self.check_actual_workers('qwen3_5_text',248046)
        self.check_actual_workers('qwen3_5_text',248044)

    def check_actual_workers(self, family, observed_native_stop=None):
        import teacher_course_worker as single
        import teacher_stepwise_worker as step
        class Vector(list):
            def tolist(self):return list(self)
            def sum(self):return sum(self)
        class Matrix:
            def __init__(self,rows):self.rows=rows;self.shape=(len(rows),len(rows[0]))
            def __getitem__(self,key):
                return Vector(self.rows[key[0]][key[1]]) if isinstance(key,tuple) else Vector(self.rows[key])
        class Batch(dict):
            def __init__(self,n):
                super().__init__(input_ids=Matrix([[5,6,7,8] for _ in range(n)]),attention_mask=Matrix([[1,1,1,1] for _ in range(n)]));self.__dict__.update(self)
            def to(self,device):return self
        messages=[];generation_options=[];template_options=[];seeds=[];loads=[]
        native_stop=248046 if family=='qwen3_5_text' else 1
        output_stop=observed_native_stop if observed_native_stop is not None else native_stop
        class Tokenizer:
            pad_token_id=248044 if family=='qwen3_5_text' else 0
            eos_token_id=native_stop
            def apply_chat_template(self,history,**kwargs):
                messages.append(copy.deepcopy(history));template_options.append(copy.deepcopy(kwargs));return json.dumps(history)
            def __call__(self,prompts,**kwargs):return Batch(len(prompts))
            def decode(self,values,**kwargs):return ''.join(chr(v) for v in values)
        class Model:
            config=SimpleNamespace(model_type='qwen2')
            generation_config=SimpleNamespace(eos_token_id=248044 if family=='qwen3_5_text' else 1)
            def forward(self,num_logits_to_keep=1):pass
            def generate(self,input_ids,attention_mask,**options):
                expected_eos=[248044,248046] if family=='qwen3_5_text' else [1]
                if options.get('eos_token_id')!=expected_eos:raise AssertionError('generate must receive effective native stop union before decoding')
                generation_options.append(options)
                generated=[]
                for token in [ord('好'),output_stop,ord('漏'),ord('出')]:
                    generated.append(token)
                    if token in options['eos_token_id']:break
                return Matrix([row+generated for row in input_ids.rows])
        torch=SimpleNamespace(manual_seed=lambda s:seeds.append(s),inference_mode=nullcontext,
                cuda=SimpleNamespace(memory_allocated=lambda:0,max_memory_allocated=lambda:0,empty_cache=lambda:None,OutOfMemoryError=MemoryError))
        class ModernModel(Model):
            config=SimpleNamespace(model_type=family)
            def forward(self,logits_to_keep=0):pass
        def loader(path):loads.append(path);return SimpleNamespace(torch=torch,tokenizer=Tokenizer(),model=ModernModel() if family!='qwen2' else Model(),stop_requested=False)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,queue=self.setup_case(root)
            a=self.enqueue(root,queue,'a_actual_single',seed=101,parameters=dict(batch=2,seed=101,repetition_penalty=1.2))
            Path(a['input_path']).write_text(json.dumps(dict(id='single',system='假引擎测试',prompt='单轮请求',temperature=0,max_new_tokens=2),ensure_ascii=False)+'\n',encoding='utf-8');a['input_sha256']=q.sha(a['input_path']);(queue/'pending/a_actual_single.json').write_text(json.dumps(a),encoding='utf-8')
            b=self.enqueue(root,queue,'b_actual_step',mode='stepwise',seed=202)
            Path(b['input_path']).write_text(json.dumps(dict(id='multi',system='假引擎测试',users=['第一轮用户','第二轮用户'],temperature=0,max_new_tokens=2),ensure_ascii=False)+'\n',encoding='utf-8');b['input_sha256']=q.sha(b['input_path']);(queue/'pending/b_actual_step.json').write_text(json.dumps(b),encoding='utf-8')
            with patch('signal.signal',side_effect=AssertionError('service worker must not install signals')):
                meta=q.TeacherQueueService(model,queue,root,loader,dict(single=single.main,stepwise=step.main)).run(2,False)
            self.assertEqual(len(loads),1);self.assertEqual(seeds,[101,202]);self.assertEqual(meta['requests_complete'],2)
            self.assertEqual(len(messages),3);self.assertEqual([m['content'] for m in messages[1]],['假引擎测试','第一轮用户'])
            self.assertEqual([m['content'] for m in messages[2]],['假引擎测试','第一轮用户','好','第二轮用户'])
            self.assertNotIn('service_pid',str(messages));self.assertEqual(generation_options[0]['repetition_penalty'],1.2);self.assertEqual(generation_options[1]['repetition_penalty'],1.05)
            sm=json.loads(Path(a['out_path']+'.meta.json').read_text());tm=json.loads((Path(b['out_path'])/'run.meta.json').read_text())
            single_raw=json.loads(Path(a['out_path']).read_text())
            rolling_raw=[json.loads(line) for line in (Path(b['out_path'])/'turns.raw.jsonl').read_text().splitlines()]
            self.assertEqual(single_raw['observed_stop_token_id'],output_stop)
            self.assertEqual(single_raw['raw_text'],'好')
            self.assertTrue(all(x['observed_stop_token_id']==output_stop and x['raw_text']=='好' for x in rolling_raw))
            self.assertTrue(sm['model_reused']);self.assertTrue(tm['model_reused']);self.assertEqual(sm['service']['model_instance_id'],tm['service']['model_instance_id'])
            self.assertEqual(sm['service']['model_load_count'],1);self.assertNotEqual(sm['service']['request_id'],tm['service']['request_id'])
            key='logits_to_keep' if family!='qwen2' else 'num_logits_to_keep'
            self.assertTrue(all(options.get(key)==1 for options in generation_options))
            for kwargs in template_options:
                if family!='qwen2':self.assertIs(kwargs.get('enable_thinking'),False)
                else:self.assertNotIn('enable_thinking',kwargs)
            for metadata in (sm,tm):
                self.assertEqual(metadata['teacher_generation_contract']['model_family'],family)
                self.assertEqual(metadata['teacher_generation_contract']['last_logits_argument'],key)
                self.assertEqual(metadata['teacher_generation_contract']['chat_template_kwargs'],{'enable_thinking':False} if family!='qwen2' else {})


if __name__=='__main__':unittest.main()
