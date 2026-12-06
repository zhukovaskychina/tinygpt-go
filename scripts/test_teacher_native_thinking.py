"""Real worker/queue execution with a fake resident engine; NOT_A_MODEL_EVAL."""
from contextlib import nullcontext
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import teacher_course_worker as w
import teacher_queue_service as q
import teacher_stepwise_worker as step


class Vector(list):
    def tolist(self):return list(self)
    def sum(self):return sum(self)


class Matrix:
    def __init__(self,rows):self.rows=rows;self.shape=(len(rows),len(rows[0]))
    def __getitem__(self,key):return Vector(self.rows[key[0]][key[1]]) if isinstance(key,tuple) else Vector(self.rows[key])


class Batch(dict):
    def __init__(self,n):
        super().__init__(input_ids=Matrix([[5,6,7,8] for _ in range(n)]),attention_mask=Matrix([[1]*4 for _ in range(n)]));self.__dict__.update(self)
    def to(self,device):return self


class NativeThinkingTests(unittest.TestCase):
    def setup(self,root,family='qwen3'):
        model=root/'snapshot/model';model.mkdir(parents=True)
        (model.parent/'verified-model.json').write_text(json.dumps(dict(local_model_path=str(model))),encoding='utf-8')
        state=dict(loads=0,seeds=[],templates=[],decodes=[],generations=0,thinking=False)
        class Tokenizer:
            pad_token_id=0;eos_token_id=1
            def apply_chat_template(self,messages,**kwargs):
                state['templates'].append((copy.deepcopy(messages),copy.deepcopy(kwargs)));state['thinking']=kwargs.get('enable_thinking',False)
                return json.dumps(messages,ensure_ascii=False)+' NATIVE_ASSISTANT_PREFIX'
            def __call__(self,prompts,**kwargs):return Batch(len(prompts))
            def decode(self,values,skip_special_tokens):
                state['decodes'].append(skip_special_tokens)
                special={1:'<|im_end|>',2:'<think>',3:'</think>'}
                return ''.join('' if skip_special_tokens and v in special else special.get(v,chr(v)) for v in values)
        class Model:
            config=SimpleNamespace(model_type=family);generation_config=SimpleNamespace(eos_token_id=1)
            def forward(self,logits_to_keep=0):pass
            def generate(self,input_ids,attention_mask,**kwargs):
                state['generations']+=1
                output=[2,ord('思'),3,ord('答'),1] if state['thinking'] else [ord('答'),1]
                output=state.get('output_override',output)
                return Matrix([row+output for row in input_ids.rows])
        torch=SimpleNamespace(manual_seed=lambda n:state['seeds'].append(n),inference_mode=nullcontext,
                 cuda=SimpleNamespace(memory_allocated=lambda:0,max_memory_allocated=lambda:0,empty_cache=lambda:None,OutOfMemoryError=MemoryError))
        def loader(path):state['loads']+=1;return SimpleNamespace(torch=torch,tokenizer=Tokenizer(),model=Model(),stop_requested=False)
        return model,state,loader

    def publish(self,root,queue,identifier,enabled,mode='single'):
        (queue/'pending').mkdir(parents=True,exist_ok=True);source=root/(identifier+'.jobs.jsonl')
        source.write_text(json.dumps(dict(id='job',system='源system',prompt='源用户',temperature=0,max_new_tokens=12),ensure_ascii=False)+'\n',encoding='utf-8')
        request=dict(id=identifier,mode=mode,input_path=str(source),input_sha256=q.sha(source),out_path=str(root/(identifier+'.raw.jsonl')),
                     parameters=dict(batch=1,seed=101 if not enabled else 202,enable_thinking=enabled))
        (queue/'pending'/(identifier+'.json')).write_text(json.dumps(request),encoding='utf-8');return request

    def test_two_actual_single_batches_switch_native_template_keep_raw_and_reuse_one_model(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,state,loader=self.setup(root);queue=root/'queue'
            a=self.publish(root,queue,'a_false',False);b=self.publish(root,queue,'b_true',True)
            meta=q.TeacherQueueService(model,queue,root,loader,dict(single=w.main,stepwise=step.main)).run(2,False)
            self.assertEqual(meta['requests_complete'],2);self.assertEqual(state['loads'],1);self.assertEqual(state['seeds'],[101,202])
            self.assertEqual([x[1]['enable_thinking'] for x in state['templates']],[False,True]);self.assertEqual(state['decodes'],[True,False])
            old=json.loads(Path(a['out_path']).read_text());new=json.loads(Path(b['out_path']).read_text())
            self.assertEqual(old['raw_text'],'答');self.assertNotIn('generated_token_ids',old)
            self.assertEqual(new['raw_text'],'<think>思</think>答<|im_end|>')
            self.assertEqual(new['generated_token_ids'],[2,ord('思'),3,ord('答'),1]);self.assertEqual(new['finish_reason'],'eos')
            self.assertTrue(new['generation_prompt_text'].endswith('NATIVE_ASSISTANT_PREFIX'))
            self.assertEqual(new['generation_prompt_token_ids'],[5,6,7,8]);self.assertEqual(new['observed_stop_token_id'],1)
            for request,enabled in [(a,False),(b,True)]:
                wm=json.loads(Path(request['out_path']+'.meta.json').read_text());status=json.loads((queue/'requests'/request['id']/'status.json').read_text())
                self.assertIs(wm['requested_enable_thinking'],enabled);self.assertIs(status['requested_enable_thinking'],enabled)
                self.assertIs(wm['teacher_generation_contract']['requested_enable_thinking'],enabled)
                self.assertEqual(wm['service']['model_load_count'],1)
            self.assertEqual(state['templates'][0][0],state['templates'][1][0])
            self.assertNotIn('request_id',str(state['templates']))
            for request,enabled in [(a,True),(b,False)]:
                path=Path(request['out_path']);before=q.sha(path);before_meta=q.sha(Path(str(path)+'.meta.json'))
                args=SimpleNamespace(model=model,jobs=Path(request['input_path']),out=path,batch=1,seed=999,limit=None,
                                     resume=True,repetition_penalty=1.05,enable_thinking=enabled)
                with self.assertRaisesRegex(ValueError,'resume generation policy'):w.main(args=args)
                self.assertEqual(q.sha(path),before);self.assertEqual(q.sha(Path(str(path)+'.meta.json')),before_meta)

    def test_strict_boolean_non_qwen3_and_stepwise_true_are_rejected(self):
        model=SimpleNamespace(config=SimpleNamespace(model_type='qwen3'))
        for value in [1,0,'true','false',None]:
            with self.assertRaises(ValueError):w.teacher_generation_contract(model,value)
        with self.assertRaises(ValueError):w.teacher_generation_contract(SimpleNamespace(config=SimpleNamespace(model_type='qwen2')),True)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();mp,state,loader=self.setup(root,'qwen2');queue=root/'queue'
            self.publish(root,queue,'a_nonqwen',True)
            meta=q.TeacherQueueService(mp,queue,root,loader,dict(single=w.main,stepwise=step.main)).run(1,False)
            self.assertEqual(meta['requests_failed_or_stopped'],1);self.assertEqual(state['generations'],0)
            args=SimpleNamespace(enable_thinking=True,batch=1,out=root/'step')
            with self.assertRaises(ValueError):step.main(args=args)
            self.assertFalse(args.out.exists())
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();mp,state,loader=self.setup(root);queue=root/'queue'
            for i,value in enumerate([1,0,'true','false',None]):
                request=self.publish(root,queue,'bad'+str(i),value)
                with self.assertRaisesRegex(ValueError,'strict boolean'):q.prepare_request(request,request['id']+'.json',root,mp)
            request=self.publish(root,queue,'step_true',True,mode='stepwise')
            with self.assertRaisesRegex(ValueError,'stepwise'):q.prepare_request(request,'step_true.json',root,mp)
            request=self.publish(root,queue,'step_false',False,mode='stepwise')
            args,_=q.prepare_request(request,'step_false.json',root,mp);self.assertIs(args.enable_thinking,False)

    def test_unclosed_thought_without_eos_remains_raw_length_not_a_fake_final(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,state,loader=self.setup(root);queue=root/'queue'
            request=self.publish(root,queue,'a_cap',True);state['output_override']=[2,ord('思')]
            meta=q.TeacherQueueService(model,queue,root,loader,dict(single=w.main,stepwise=step.main)).run(1,False)
            raw=json.loads(Path(request['out_path']).read_text())
            self.assertEqual(raw['raw_text'],'<think>思');self.assertEqual(raw['generated_token_ids'],[2,ord('思')])
            self.assertEqual(raw['finish_reason'],'length');self.assertIsNone(raw['observed_stop_token_id'])
            self.assertNotIn('</think>',raw['raw_text']);self.assertEqual(meta['model_load_count'],1)


if __name__=='__main__':unittest.main()
