"""Native loader/policy regressions with no actual model or CUDA context."""
from pathlib import Path
import json
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import teacher_course_worker as w
import teacher_queue_service as q
import teacher_stepwise_worker as step


class Qwen35NativeTests(unittest.TestCase):
    def fake_modules(self,family):
        state=[];text=SimpleNamespace(model_type='qwen3_5_text')
        cfg=SimpleNamespace(model_type=family,text_config=text if family=='qwen3_5' else None)
        class Tokenizer:
            pad_token_id=None;eos_token='NATIVE_EOS'
        tokenizer=Tokenizer()
        class Loaded:
            config=text if family.startswith('qwen3_5') else cfg
            def to(self,device):state.append(('device',device));return self
            def eval(self):state.append(('eval',));return self
        def auto_config(*args,**kwargs):state.append(('config',args,kwargs));return cfg
        def tok(*args,**kwargs):state.append(('tokenizer',args,kwargs));return tokenizer
        def load_auto(*args,**kwargs):
            if family.startswith('qwen3_5'):raise RuntimeError('AutoModel used for qwen3_5; explicit official text class required')
            state.append(('auto',args,kwargs));return Loaded()
        def load_text(*args,**kwargs):
            if not kwargs.get('output_loading_info'):raise RuntimeError('Qwen3.5 loading info was not requested')
            state.append(('text',args,kwargs))
            return Loaded(),modules.get('loading_info',dict(missing_keys=[],unexpected_keys=[],mismatched_keys=[],error_msgs=[]))
        modules={'torch':SimpleNamespace(bfloat16='bf16'),
            'transformers':SimpleNamespace(AutoConfig=SimpleNamespace(from_pretrained=auto_config),
                AutoTokenizer=SimpleNamespace(from_pretrained=tok),AutoModelForCausalLM=SimpleNamespace(from_pretrained=load_auto),
                Qwen3_5ForCausalLM=SimpleNamespace(from_pretrained=load_text))}
        return modules,state,text,tokenizer

    def test_service_loader_selects_official_text_class_from_actual_outer_config(self):
        modules,state,text,tok=self.fake_modules('qwen3_5')
        with patch.dict(sys.modules,modules):engine=q.load_engine(Path('/local/frozen/model'))
        call=next(x for x in state if x[0]=='text')
        self.assertIs(call[2]['config'],text)
        self.assertTrue(call[2]['local_files_only']);self.assertFalse(call[2]['trust_remote_code'])
        self.assertEqual(call[2]['attn_implementation'],'sdpa');self.assertEqual(call[2]['torch_dtype'],'bf16')
        self.assertIs(engine.tokenizer,tok);self.assertEqual(tok.pad_token,'NATIVE_EOS')
        self.assertEqual(state.count(('device','cuda')),1)

    def test_old_qwen2_and_qwen3_keep_auto_loader_contract(self):
        for family in ('qwen2','qwen3'):
            modules,state,_,_=self.fake_modules(family)
            with patch.dict(sys.modules,modules):q.load_engine(Path('/local/frozen/model'))
            self.assertEqual(sum(x[0]=='auto' for x in state),1)
            self.assertFalse(any(x[0]=='text' for x in state))

    def test_thinking_false_is_explicit_for_qwen35_not_native_default_true(self):
        for family in ('qwen3_5_text','qwen3_5'):
            model=SimpleNamespace(config=SimpleNamespace(model_type=family,text_config=SimpleNamespace(model_type='qwen3_5_text')))
            for enabled in (False,True):
                c=w.teacher_generation_contract(model,enabled)
                self.assertEqual(c['chat_template_kwargs'],{'enable_thinking':enabled})
                self.assertIs(c['raw_decode_skip_special_tokens'],not enabled)

    def test_malformed_composite_config_refuses_before_model_or_device(self):
        modules,state,_,_=self.fake_modules('qwen3_5')
        modules['transformers'].AutoConfig.from_pretrained=lambda *a,**k:SimpleNamespace(model_type='qwen3_5',text_config=None)
        with patch.dict(sys.modules,modules),self.assertRaisesRegex(ValueError,'text_config'):
            q.load_engine(Path('/local/frozen/model'))
        self.assertFalse(any(x[0] in ('device','text','auto') for x in state))

    def test_text_missing_mismatched_or_unexpected_keys_refuse_before_cuda(self):
        for info in [dict(missing_keys=['model.layers.0.self_attn.q_proj.weight']),
                     dict(mismatched_keys=[('lm_head.weight',[2,3],[2,4])]),
                     dict(unexpected_keys=['model.language_model.layers.0.self_attn.q_proj.weight']),
                     dict(error_msgs=['could not map text checkpoint'])]:
            modules,state,_,_=self.fake_modules('qwen3_5')
            complete=dict(missing_keys=[],unexpected_keys=[],mismatched_keys=[],error_msgs=[]);complete.update(info)
            modules['loading_info']=complete
            with patch.dict(sys.modules,modules),self.assertRaisesRegex(ValueError,'loading'):
                q.load_engine(Path('/local/frozen/model'))
            self.assertNotIn(('device','cuda'),state)

    def test_official_unused_vision_and_mtp_info_are_retained(self):
        modules,state,_,_=self.fake_modules('qwen3_5')
        info=dict(missing_keys=[],unexpected_keys=['model.visual.blocks.0.weight','mtp.layers.0.weight'],mismatched_keys=[],error_msgs=[])
        modules['loading_info']=info
        with patch.dict(sys.modules,modules):engine=q.load_engine(Path('/local/frozen/model'))
        self.assertEqual(engine.model._teacher_native_loading_info['loading_info'],info)

    def test_actual_5_3_native_set_schema_remains_lossless_json_evidence(self):
        modules,state,_,_=self.fake_modules('qwen3_5')
        modules['loading_info']=dict(missing_keys=set(),unexpected_keys={'mtp.layers.0.weight','model.visual.blocks.0.weight'},mismatched_keys=set(),error_msgs=[])
        with patch.dict(sys.modules,modules):engine=q.load_engine(Path('/local/frozen/model'))
        result=json.loads(json.dumps(engine.model._teacher_native_loading_info))
        self.assertEqual(set(result['loading_info']['unexpected_keys']),{'mtp.layers.0.weight','model.visual.blocks.0.weight'})
        self.assertEqual(result['loading_info']['missing_keys'],[])

    def test_absent_loading_evidence_is_not_assumed_empty(self):
        modules,state,_,_=self.fake_modules('qwen3_5');modules['loading_info']={}
        with patch.dict(sys.modules,modules),self.assertRaisesRegex(ValueError,'loading'):
            q.load_engine(Path('/local/frozen/model'))
        self.assertNotIn(('device','cuda'),state)

    def test_stop_ids_are_sorted_strict_int_union_not_boolean(self):
        model=SimpleNamespace(generation_config=SimpleNamespace(eos_token_id=[248044,248044]))
        tok=SimpleNamespace(eos_token_id=248046)
        self.assertEqual(w.effective_eos_token_ids(model,tok),[248044,248046])
        for invalid in [True,'248044',-1,1.0,[248044,True]]:
            model.generation_config.eos_token_id=invalid
            with self.assertRaises(ValueError):w.effective_eos_token_ids(model,tok)

    def test_both_standalone_workers_acquire_through_shared_loader(self):
        from test_teacher_native_thinking import NativeThinkingTests
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();model,state,make=NativeThinkingTests().setup(root,'qwen3_5_text')
            engine=make(model);runtime=(engine.torch,engine.tokenizer,engine.model)
            jobs=root/'single.jobs';jobs.write_text(json.dumps(dict(id='one',system='线上文字伙伴',prompt='你好',temperature=0,max_new_tokens=4))+'\n',encoding='utf8')
            args=SimpleNamespace(model=model,jobs=jobs,out=root/'single.raw',batch=1,seed=1,limit=None,resume=False,repetition_penalty=1.05,enable_thinking=False)
            with patch.object(w,'load_native_teacher',return_value=runtime) as shared:w.main(args=args)
            shared.assert_called_once_with(model)
            trajectory=root/'trajectory';trajectory.write_text(json.dumps(dict(id='two',system='线上文字伙伴',users=['你好','再说一句'],temperature=0,max_new_tokens=4))+'\n',encoding='utf8')
            args=SimpleNamespace(model=model,trajectories=trajectory,out=root/'rolling',batch=1,seed=2,enable_thinking=False)
            with patch.object(step,'load_native_teacher',return_value=runtime) as shared:step.main(args=args)
            shared.assert_called_once_with(model)
            self.assertEqual(json.loads((root/'single.raw').read_text())['finish_reason'],'eos')
            self.assertEqual(len((root/'rolling/turns.raw.jsonl').read_text().splitlines()),2)


if __name__=='__main__':unittest.main()
