"""One resident teacher; balanced content stopping, immutable raw receipts."""
import argparse,collections,json,math,os,re,signal,time,traceback
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from knowledge_checks import admit,canonical,digest,question_key,parse_card
from teacher_course_worker import load_native_teacher,teacher_generation_contract,effective_eos_token_ids,sha

SYSTEM='你编写中国小学生基础知识问答。最终答复只输出严格JSON数组，包含4个不同问答对象，每个对象仅有question和answer两个中文字符串字段。每题只问指定领域和主题中的一个简单知识点，不强制套场景。语文题必须确实考词义、句式、标点或表达，不能改成道德教育。自然科学题只写清楚、稳妥的基础事实，避免绝对化与没有条件的因果。生活和社会题区分合理建议与唯一规则，不能把个人偏好说成硬性标准。问题要自足、自然、对象清楚；答案用一至三句给出必要事实或条件，不为了凑字数增添理由。避开医学疾病、法律、时事、复杂统计、未经核实的历史引文。不把淋雨与生病简单等同，不把疑问词谁误说成代词指代不清，不编造必须储存到地下室之类场景外要求。不出让人强行批评正常表达的题。不会就换一道同主题的简单题。只输出问答，不输出思考、Markdown、题型标签或其他字段。'
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds')
def put(path,value):
    temporary=path.with_suffix('.tmp');temporary.write_text(canonical(value)+'\n',encoding='utf-8');os.replace(temporary,path)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--model',type=Path,required=True);p.add_argument('--batch',type=int,default=256);args=p.parse_args()
    root=args.root;manifest=json.loads((root/'input-manifest.json').read_text());out=root/'outputs';out.mkdir(exist_ok=False)
    state={'started_at':now(),'status':'verifying','pid':os.getpid(),'student_training_started':False,'deployment':False,'model_load_count':0,'accepted_rows':0,'accepted_characters':0,'attempted':0,'rejections':{},'buckets':{},'batch':args.batch};started=time.monotonic();stop=False
    def progress(status=None):
        if status:state['status']=status
        state.update(updated_at=now(),elapsed_seconds=round(time.monotonic()-started,1));put(root/'progress.json',state);print('progress='+canonical(state),flush=True)
    def stopping(*_):
        nonlocal stop
        stop=True
    for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,stopping)
    progress()
    try:
        for name,item in manifest['files'].items():
            if sha(root/'inputs'/name)!=item['sha256']:raise ValueError('input SHA drift '+name)
        model_manifest=args.model.parent/'verified-model.json'
        if sha(model_manifest)!=manifest['teacher_manifest_sha256']:raise ValueError('model manifest SHA')
        model_info=json.loads(model_manifest.read_text())
        if Path(model_info['local_model_path']).resolve()!=args.model.resolve():raise ValueError('model path')
        for item in model_info['files']:
            path=args.model/item['file']
            if path.stat().st_size!=item['bytes'] or sha(path)!=item['sha256']:raise ValueError('model integrity '+str(path))
        state.update(model_manifest_sha256=sha(model_manifest),input_manifest_sha256=sha(root/'input-manifest.json'),code_sha256={p.name:sha(p) for p in (root/'source').glob('*.py')});progress('loading_model')
        torch,tok,model=load_native_teacher(args.model);state['model_load_count']=1;torch.manual_seed(manifest['seed'])
        from transformers.models.qwen3_5 import modeling_qwen3_5 as native
        import importlib.metadata
        if native.fused_recurrent_gated_delta_rule is None:raise ValueError('required scoped FLA kernels not loaded')
        state['fast_kernel_packages']={name:importlib.metadata.version(name) for name in ['fla-core','flash-linear-attention','einops']}
        contract=teacher_generation_contract(model,True);eos=effective_eos_token_ids(model,tok);state['generation_contract']=contract;state['effective_eos_token_ids']=eos
        jobs=[json.loads(line) for line in (root/'inputs/jobs.jsonl').open()];existing=json.loads((root/'inputs/existing-knowledge.json').read_text());seen_questions={r['question'] for r in existing};seen_rows={r['messages_sha256'] for r in existing};seen_answers=set()
        forbidden=re.compile('|'.join(map(re.escape,json.loads((root/'inputs/forbidden-entities.json').read_text()))));bucket_chars=collections.Counter();rejects=collections.Counter();pos=0;pilot=True;tokens=0;gen_seconds=0.;batch_size=24
        state['budget_protocol']={'thinking_tokens':256,'final_tokens':768,'qas_per_card':4,'controller_boundary_supplied_separately':True,'source':'https://github.com/QwenLM/Qwen3/blob/main/docs/source/getting_started/thinking_budget.md'};progress('pilot')
        with (out/'raw-generations.jsonl').open('x',buffering=1) as raw,(out/'candidates.jsonl').open('x',buffering=1) as good,(out/'rejected.jsonl').open('x',buffering=1) as bad,(out/'raw-thinking.jsonl').open('x',buffering=1) as raw_thinking:
            while pos<len(jobs) and not stop:
                if len(bucket_chars)==manifest['buckets'] and min(bucket_chars.values())>=manifest['bucket_content_target']:break
                batch=[];batch_start=pos
                while pos<len(jobs) and len(batch)<batch_size:
                    job=jobs[pos];pos+=1;key=str(job['grade'])+':'+job['domain']
                    if bucket_chars[key]<manifest['bucket_content_target']:batch.append(job)
                if not batch:continue
                prompts=[];requests=[]
                for job in batch:
                    prompt=f"编写4道{job['grade']}年级的基础知识问答。领域：{job['domain']}；主题：{job['topic']}。从定义、用途、条件、例子等不同方面提问，别重复改写同一道题。问题简短，答案一至两句，以准确为先，不计数字数、不凑长度。只需简要核对概念和因果，然后给最终JSON数组。参考角度：{job['angle']}。"
                    messages=[{'role':'system','content':SYSTEM},{'role':'user','content':prompt}];requests.append(messages);prompts.append(tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,**contract['chat_template_kwargs']))
                t=time.monotonic();phase_one=[];phase_one_text=[];continuations=[];controllers=[];partial_finals=[]
                options={'do_sample':True,'temperature':0.6,'top_p':0.95,'top_k':20,'repetition_penalty':1.05,'pad_token_id':tok.pad_token_id,'eos_token_id':eos,'use_cache':True}
                if contract['last_logits_argument']:options[contract['last_logits_argument']]=1
                encoded=tok(prompts,padding=True,return_tensors='pt').to('cuda');first_width=encoded.input_ids.shape[1]
                try:
                    with torch.inference_mode():first=model.generate(**encoded,**options,max_new_tokens=256)
                    for index,job in enumerate(batch):
                        ids=first[index,first_width:].tolist();end=next((i for i,x in enumerate(ids) if x in eos),None);actual=ids[:end] if end is not None else ids
                        text=tok.decode(actual,skip_special_tokens=False);phase_one.append(ids[:end+1] if end is not None else ids);phase_one_text.append(text)
                        supplied='' if '</think>' in text else '\n检查预算已用完，请直接输出最终问答JSON。\n</think>\n\n'
                        controllers.append(supplied);partial_finals.append(text.split('</think>',1)[1] if '</think>' in text else '')
                        continuations.append(prompts[index]+text+supplied)
                        raw_thinking.write(canonical({'id':job['id'],'generated_token_ids':phase_one[-1],'raw_text':tok.decode(phase_one[-1],skip_special_tokens=False),'initial_prompt_text':prompts[index],'supplied_controller_segment':supplied,'generated_at':now()})+'\n')
                    del first,encoded
                    encoded=tok(continuations,padding=True,return_tensors='pt',add_special_tokens=False).to('cuda');width=encoded.input_ids.shape[1]
                    with torch.inference_mode():sequences=model.generate(**encoded,**options,max_new_tokens=768)
                except torch.cuda.OutOfMemoryError:
                    if 'encoded' in locals():del encoded
                    if 'first' in locals():del first
                    torch.cuda.empty_cache()
                    if batch_size==1:raise
                    pos=batch_start;batch_size=max(1,batch_size//2);state['batch']=batch_size;progress('oom_retry');continue
                elapsed=time.monotonic()-t;batch_tokens=0;gen_seconds+=elapsed
                for index,job in enumerate(batch):
                    ids=sequences[index,width:].tolist();end=next((i for i,x in enumerate(ids) if x in eos),None);actual=ids[:end] if end is not None else ids;finish='eos' if end is not None else 'length';text=tok.decode(actual,skip_special_tokens=False)
                    receipt={'id':job['id'],'job':job,'input_messages':requests[index],'input_sha256':digest(requests[index]),'raw_text':tok.decode(ids[:end+1] if end is not None else ids,skip_special_tokens=False),'parse_text':partial_finals[index]+text,'generation_prompt_text':continuations[index],'initial_generation_prompt_text':prompts[index],'thinking_generated_token_ids':phase_one[index],'thinking_raw_text':phase_one_text[index],'supplied_controller_segment':controllers[index],'budget_protocol':state['budget_protocol'],'generated_token_ids':ids[:end+1] if end is not None else ids,'finish_reason':finish,'observed_stop_token_id':ids[end] if end is not None else None,'completion_tokens':len(actual)+len(phase_one[index]),'batch_elapsed_seconds':elapsed,'actual_batch_size':len(batch),'generated_at':now()};raw.write(canonical(receipt)+'\n');batch_tokens+=len(actual)+len(phase_one[index]);state['attempted']+=1
                    try:
                        if finish!='eos':raise ValueError('truncated card')
                        final,items=parse_card(partial_finals[index]+text)
                    except (ValueError,TypeError) as error:
                        rejects['card:'+str(error)]+=1;bad.write(canonical({'id':job['id'],'reason':str(error)})+'\n');continue
                    for qa_index,item in enumerate(items,1):
                        try:
                            messages=admit(canonical(item),finish,forbidden);signature=digest(messages);qkey=question_key(messages[0]['content']);akey=digest([job['grade'],job['domain'],job['topic'],messages[1]['content']])
                            if qkey in seen_questions or signature in seen_rows:raise ValueError('duplicate question/row')
                            if akey in seen_answers:raise ValueError('duplicate same-topic answer')
                            row={'id':job['id']+'-q'+str(qa_index),'capability':'knowledge','subject':'knowledge','category':'knowledge5-'+job['domain'],'format':'direct','source_document_id':job['parent'],'fact_id':'question:'+digest(messages[0]['content']),'source_origin_class':'new','messages':messages,'split':'construction-open; final topic-group split pending','quality_status':'teacher-distilled-not-independently-content-audited','training_ready':False,'deployment':False,'metadata':{'grade':job['grade'],'domain':job['domain'],'topic':job['topic'],'angle':job['angle'],'scene':job['scene'],'synthetic':True,'independent_fact_certified':False,'same_topic_parent_split_required':True,'teacher':'Qwen/Qwen3.5-9B','raw_generation_id':job['id'],'raw_qa_index':qa_index,'teacher_reasoning_budgeted':True,'raw_thoughts_in_student_messages':False,'semantic_content_independently_audited':False}}
                            good.write(canonical(row)+'\n');seen_questions.add(qkey);seen_rows.add(signature);seen_answers.add(akey);count=sum(len(m['content']) for m in messages);key=str(job['grade'])+':'+job['domain'];bucket_chars[key]+=count;state['accepted_rows']+=1;state['accepted_characters']+=count
                        except (ValueError,TypeError,KeyError) as error:
                            rejects[str(error)]+=1;bad.write(canonical({'id':job['id']+'-q'+str(qa_index),'reason':str(error),'raw_receipt_id':job['id']})+'\n')
                tokens+=batch_tokens;del encoded,sequences
                state.update(rejections=dict(rejects),buckets=dict(bucket_chars),generated_tokens=tokens,generation_seconds=round(gen_seconds,2),last_batch_tokens_per_second=round(batch_tokens/elapsed,1),accepted_characters_per_generation_second=round(state['accepted_characters']/gen_seconds,2),gpu_peak_memory_mib=round(torch.cuda.max_memory_allocated()/2**20),batch=batch_size)
                progress()
                if pilot:
                    pilot=False;state['pilot_accepted']=state['accepted_rows'];state['pilot_attempted']=state['attempted'];progress('pilot_ready')
                    while not (root/'continue.flag').exists() and not stop:time.sleep(2)
                    if stop:break
                    batch_size=args.batch;progress('running')
        complete=len(bucket_chars)==manifest['buckets'] and min(bucket_chars.values())>=manifest['bucket_content_target']
        state.update(finished_at=now(),status='complete' if complete else 'stopped' if stop else 'insufficient_after_jobs',output_sha256={p.name:sha(p) for p in out.glob('*.jsonl')});progress();put(root/'completed.meta.json',state)
    except BaseException:
        state.update(status='failed',finished_at=now(),error=traceback.format_exc());progress();put(root/'completed.meta.json',state);raise
    finally:print('finished_at='+now(),flush=True)
if __name__=='__main__':main()
