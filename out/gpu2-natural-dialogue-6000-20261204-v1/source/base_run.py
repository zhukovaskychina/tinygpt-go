"""One resident offline teacher, real rolling history and pure-function tools."""
import argparse
import ast
from collections import Counter
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import time
import traceback

from teacher_course_worker import load_native_teacher, teacher_generation_contract, effective_eos_token_ids
from build_planning_tools import adapt_wire, restore_wire

LABELS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def put(p,x):
    temp=p.with_suffix('.tmp');temp.write_text(dumps(x)+'\n',encoding='utf-8');os.replace(temp,p)
def basic(text,stop):
    if stop!='eos':raise ValueError('truncated generation')
    if not text.strip():raise ValueError('empty answer')
    if any(x in text for x in LABELS) or '<think>' in text or '</think>' in text:raise ValueError('forbidden marker')
    if any(x in text for x in ('\r','\x00')):raise ValueError('control character')

def numeric(expr):
    tree=ast.parse(expr.replace('×','*').replace('÷','/').replace('−','-'),mode='eval')
    def go(n):
        if isinstance(n,ast.Expression):return go(n.body)
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):return n.value
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return -go(n.operand)
        if isinstance(n,ast.BinOp) and isinstance(n.op,(ast.Add,ast.Sub,ast.Mult,ast.Div)):
            a,b=go(n.left),go(n.right)
            if isinstance(n.op,ast.Add):return a+b
            if isinstance(n.op,ast.Sub):return a-b
            if isinstance(n.op,ast.Mult):return a*b
            return a/b
        raise ValueError('unsupported expression')
    result=go(tree)
    if abs(result)>10**9:raise ValueError('out of range')
    return result

def check_math(row,text):
    match=re.search(r'(?:答案|答)\s*[：:]\s*([^\n]+)\s*$',text)
    if not match:raise ValueError('missing final answer line')
    answer=match.group(1).strip().rstrip('。.!！ ')
    expected=row['expected']
    if isinstance(expected,str):
        if answer!=expected:raise ValueError('wrong comparison conclusion')
        if len(text[:match.start()].strip())<3:raise ValueError('missing comparison explanation')
        return
    ans=re.fullmatch(r'(-?\d+(?:\.\d+)?)\s*'+re.escape(row['unit']),answer)
    if not ans or abs(float(ans.group(1))-expected)>1e-8:raise ValueError('wrong final value/unit')
    equations=re.findall(r'(?<![\d.])([\d.()+\-×÷*/ −]+\s*=\s*[\d.()+\-×÷*/ −]+(?:\s*=\s*[\d.()+\-×÷*/ −]+)*)',text[:match.start()])
    if not equations:raise ValueError('no checkable arithmetic step')
    for equation in equations:
        values=[numeric(x.strip()) for x in equation.split('=')]
        if max(values)-min(values)>1e-7:raise ValueError('incorrect arithmetic step')

def check_memory(row,messages):
    replies=[m['content'] for m in messages if m['role']=='assistant']
    for turn,checks in row['checks'].items():
        value=replies[int(turn)-1]
        if any(x not in value for x in checks.get('include',[])):raise ValueError('missing remembered value')
        if any(x in value for x in checks.get('exclude',[])):raise ValueError('obsolete value returned')
        if checks.get('forbid_digits') and re.search(r'\d',value):raise ValueError('invented meeting date/time')

def execute(row,call,remaining):
    if not isinstance(call,dict) or set(call)!={'call_id','name','arguments'}:raise ValueError('call envelope')
    if not isinstance(call['call_id'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,32}',call['call_id']):raise ValueError('call id')
    name_to_kind={v:k for k,v in row['names'].items()}
    permitted={s['name'] for s in row['schemas']}
    if call['name'] not in permitted:raise ValueError('unknown tool')
    kind=name_to_kind[call['name']];args=call['arguments']
    if not isinstance(args,dict):raise ValueError('arguments object')
    if kind=='lookup':
        if set(args)!={'item'} or not isinstance(args['item'],str):raise ValueError('lookup args')
        index=next((i for i,op in enumerate(remaining) if op['kind']=='lookup' and op['item']==args['item']),None)
        if index is None:raise ValueError('wrong lookup')
        remaining.pop(index)
        return {'ok':False,'error':'service_unavailable'}
    if set(args)!=set(row['keys']) or any(type(args[k]) not in (int,float) for k in row['keys']):raise ValueError('numeric args')
    a,b=[args[k] for k in row['keys']]
    index=next((i for i,op in enumerate(remaining) if op['kind']==kind and (op['values']==[a,b] or kind in ('add','multiply') and op['values']==[b,a])),None)
    if index is None:raise ValueError('wrong arguments or outdated user values')
    # A dependent operation may only consume values from completed operations.
    if kind in ('add','subtract') and any(op['kind']=='multiply' for op in remaining):raise ValueError('dependency not executed')
    remaining.pop(index)
    result={'multiply':lambda:a*b,'add':lambda:a+b,'subtract':lambda:a-b}[kind]()
    return {'value':result}

class Runner:
    def __init__(self,args):
        self.args=args;self.root=args.root;self.started=now();self.clock=time.monotonic();self.stop=False
        self.state={'started_at':self.started,'status':'initializing','teacher_only':True,'student_training_started':False,'deployment':False,'pid':os.getpid(),'counts':{},'quality':'teacher-distilled-not-independently-content-audited'}
        self.counts=Counter();self.accepted={};self.failed=Counter();self.seen=set();self.tokens=0;self.seconds=0.;self.last_heartbeat=0
        self.out=self.root/'outputs';self.out.mkdir(exist_ok=False)
        self.raw=(self.out/'raw-generations.jsonl').open('x',encoding='utf-8',buffering=1)
        self.good=(self.out/'candidates.jsonl').open('x',encoding='utf-8',buffering=1)
        self.bad=(self.out/'rejected.jsonl').open('x',encoding='utf-8',buffering=1)
        self.progress('verifying_model')
    def progress(self,status=None):
        if status:self.state['status']=status
        self.state.update(updated_at=now(),counts=dict(self.counts),accepted=dict(self.accepted),rejection_reasons=dict(self.failed),generated_tokens=self.tokens,generation_seconds=round(self.seconds,3),elapsed_seconds=round(time.monotonic()-self.clock,1),selected_batch=self.args.batch)
        put(self.root/'progress.json',self.state)
        print('progress='+dumps(self.state),flush=True)
    def verify(self):
        mpath=self.args.model.parent/'verified-model.json';m=json.loads(mpath.read_text())
        if Path(m['local_model_path']).resolve()!=self.args.model.resolve():raise ValueError('model path mismatch')
        self.state.update(teacher_repository=m['repository'],model_manifest_sha256=sha(mpath),model=str(self.args.model))
        for item in m['files']:
            p=self.args.model/item['file']
            if p.stat().st_size!=item['bytes'] or sha(p)!=item['sha256']:raise ValueError('model SHA mismatch: '+str(p))
            print('verified_model_file='+p.name,flush=True)
        manifest=json.loads((self.root/'input-manifest.json').read_text())
        for name,item in manifest['files'].items():
            if sha(self.root/'inputs'/name)!=item['sha256']:raise ValueError('input SHA drift')
        self.state['input_manifest_sha256']=sha(self.root/'input-manifest.json')
        self.state['source_sha256']={p.name:sha(p) for p in (self.root/'source').glob('*.py')}
        self.progress('loading_model')
    def load(self):
        self.torch,self.tok,self.model=load_native_teacher(self.args.model)
        self.contract=teacher_generation_contract(self.model,False)
        self.eos=effective_eos_token_ids(self.model,self.tok)
        self.torch.manual_seed(20261204);self.state['model_load_count']=1
        self.state['torch_version']=self.torch.__version__;self.state['model_loaded_at']=now()
        self.progress('running')
    def generate(self,requests,maximum):
        results=[];pos=0;batch_size=self.args.batch
        while pos<len(requests):
            if self.stop:raise InterruptedError('stop requested at batch boundary')
            batch=requests[pos:pos+batch_size]
            prompts=[]
            for ident,messages in batch:
                if any(x in m['content'] for m in messages for x in LABELS):raise ValueError('input marker')
                prompts.append(self.tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,**self.contract['chat_template_kwargs']))
            tensors=self.tok(prompts,padding=True,return_tensors='pt').to('cuda');width=tensors.input_ids.shape[1]
            temperature=getattr(self,'temperature',0.)
            options=dict(max_new_tokens=maximum,do_sample=temperature>0,use_cache=True,pad_token_id=self.tok.pad_token_id,eos_token_id=self.eos,repetition_penalty=1.05)
            if temperature>0:options.update(temperature=temperature,top_p=.9)
            if self.contract['last_logits_argument']:options[self.contract['last_logits_argument']]=1
            t=time.monotonic()
            try:
                with self.torch.inference_mode():seq=self.model.generate(**tensors,**options)
            except self.torch.cuda.OutOfMemoryError:
                del tensors;self.torch.cuda.empty_cache()
                if batch_size==1:raise
                batch_size=max(1,batch_size//2);print('oom_reduced_batch='+str(batch_size),flush=True);continue
            elapsed=time.monotonic()-t;self.seconds+=elapsed
            for i,(ident,messages) in enumerate(batch):
                ids=seq[i,width:].tolist();end=next((j for j,x in enumerate(ids) if x in self.eos),None)
                actual=ids[:end] if end is not None else ids
                text=self.tok.decode(actual,skip_special_tokens=True);stop='eos' if end is not None else 'length'
                record={'id':ident,'input_messages':messages,'input_sha256':hashlib.sha256(dumps(messages).encode()).hexdigest(),'raw_text':text,'finish_reason':stop,'generated_token_ids':ids[:end+1] if end is not None else ids,'completion_tokens':len(actual),'prompt_tokens':int(tensors.attention_mask[i].sum()),'generated_at':now(),'batch_elapsed_seconds':elapsed,'actual_batch_size':len(batch)}
                self.raw.write(dumps(record)+'\n');self.tokens+=len(actual);results.append(record)
            pos+=len(batch);del tensors,seq
            self.state['gpu_peak_memory_mib']=round(self.torch.cuda.max_memory_allocated()/2**20)
            self.state['last_batch_tokens_per_second']=round(sum(r['completion_tokens'] for r in results[-len(batch):])/max(elapsed,.001),1)
            self.progress()
        return results
    def reject(self,row,error):
        self.counts[row['capability']+':attempted']+=1;self.failed[str(error)]+=1
        self.bad.write(dumps({'id':row['id'],'capability':row['capability'],'reason':str(error),'input':row})+'\n')
    def accept(self,row,messages,extra=None):
        for m in messages:
            if any(x in m['content'] for x in LABELS):raise ValueError('candidate marker')
        key=hashlib.sha256(dumps(messages).encode()).hexdigest()
        if key in self.seen:raise ValueError('exact duplicate messages')
        self.seen.add(key)
        item={'id':row['id'],'capability':row['capability'],'subject':row['capability'],'category':'gpu2-'+str(row.get('family',row.get('subject','knowledge'))),'document_id':row['id'],'split':'construction-open; final group split pending','messages':messages,'teacher':self.state['teacher_repository'],'quality_status':'teacher-distilled-not-independently-content-audited','mechanical_checks_passed':True,'training_ready':False,'deployment':False,'source_input_sha256':hashlib.sha256(dumps(row).encode()).hexdigest(),'metadata':{'grade':row.get('grade'),'topic':row.get('topic'),'synthetic':True,'semantic_content_independently_audited':False}}
        if extra:item.update(extra)
        self.good.write(dumps(item)+'\n');self.counts[row['capability']+':attempted']+=1
        self.accepted[row['capability']]=self.accepted.get(row['capability'],0)+1
    def singles(self,rows,kind):
        requests=[]
        for row in rows:
            if kind=='knowledge':
                system='你为中国小学生编写简短、准确的学习问答。只输出严格JSON对象，键仅为question和answer，值均为中文字符串。不输出思考、Markdown、编号或附加说明。问题必须自足，不依赖未提供的课文、图片或选项。答案简短，避免争议事实、医疗建议和未经核实的引文。'
                prompt=f"编写一道适合{row['grade']}年级的问题及答案。领域：{row['subject']}；主题：{row['topic']}；角度：{row['angle']}。用具体、自然的儿童生活例子，避免只换数字或姓名。"
            else:
                system='你是小学生的学习伙伴。给出简短且必要的解题过程，算式必须正确。算术题用阿拉伯数字和加减乘除算式，最后一行严格写“答案：数值”，题目有单位时紧跟单位。比较推理题说明依据，最后一行严格写“答案：是”“答案：否”或“答案：无法确定”。不要添加题型标签或继续出题。'
                prompt=row['question']
            requests.append((row['id'],[{'role':'system','content':system},{'role':'user','content':prompt}]))
        outputs=self.generate(requests,256 if kind=='knowledge' else 192)
        for row,result in zip(rows,outputs):
            try:
                text=result['raw_text'];basic(text,result['finish_reason'])
                if kind=='knowledge':
                    parsed=json.loads(text)
                    if not isinstance(parsed,dict) or set(parsed)!={'question','answer'} or any(not isinstance(parsed[k],str) or not parsed[k].strip() for k in parsed):raise ValueError('knowledge JSON schema')
                    if len(parsed['question'])>240 or len(parsed['answer'])>400:raise ValueError('knowledge length')
                    messages=[{'role':'user','content':parsed['question']},{'role':'assistant','content':parsed['answer']}]
                else:
                    check_math(row,text);messages=[{'role':'user','content':row['question']},{'role':'assistant','content':text}]
                self.accept(row,messages)
            except Exception as e:self.reject(row,e)
        self.progress()
    def dialogues(self,rows):
        system='你是孩子的线上文字学习伙伴。每轮用一两句自然中文回答，不额外扩展。以用户最新明确提供的信息为准，分清用户和朋友；代词指向不清才追问。不编造日期、经历或已完成的操作，不把自己的例子当用户事实。完成就停，不使用题型标签。'
        histories={r['id']:[] for r in rows};blocked={}
        for turn in range(6):
            active=[r for r in rows if r['id'] not in blocked]
            requests=[]
            for row in active:
                history=histories[row['id']];history.append({'role':'user','content':row['users'][turn]})
                requests.append((row['id']+f':t{turn+1}',[{'role':'system','content':system},*history]))
            for row,result in zip(active,self.generate(requests,128)):
                try:
                    basic(result['raw_text'],result['finish_reason']);histories[row['id']].append({'role':'assistant','content':result['raw_text']})
                except Exception as e:blocked[row['id']]=str(e)
        for row in rows:
            try:
                if row['id'] in blocked:raise ValueError(blocked[row['id']])
                check_memory(row,histories[row['id']]);self.accept(row,histories[row['id']])
            except Exception as e:self.reject(row,e)
        self.progress()
    def reading(self,rows):
        system='你是小学阅读题编写员。只根据给出的完整短文编写两道自然问题并回答。不能引入课外知识，不能把猜测变成事实。只输出长度为2的严格JSON数组，每项键仅为kind、question、answer、evidence；evidence是原文逐字摘录的字符串列表。literal问人物或动作，sequence问经过先后，cause问原因，summary概括大意，time问时间。insufficient必须问文中没有交代的具体信息，答案严格为“短文没有说明，无法确定。”，evidence为空。其他题如原文没有依据也必须回答该句并使用空evidence。不得输出题型标签、Markdown或额外文字。'
        requests=[(r['id'],[{'role':'system','content':system},{'role':'user','content':f"面向{r['grade']}年级。两题类型依次为{r['target_kinds'][0]}、{r['target_kinds'][1]}。完整短文：\n{r['passage']}"}]) for r in rows]
        outputs=self.generate(requests,768)
        for row,result in zip(rows,outputs):
            try:
                text=result['raw_text'];basic(text,result['finish_reason']);parsed=json.loads(text)
                if not isinstance(parsed,list) or len(parsed)!=2:raise ValueError('reading JSON must contain two QAs')
                pending=[]
                for j,(qa,kind) in enumerate(zip(parsed,row['target_kinds'])):
                    if not isinstance(qa,dict) or set(qa)!={'kind','question','answer','evidence'} or qa['kind']!=kind:raise ValueError('reading QA schema/kind')
                    if any(not isinstance(qa[k],str) or not qa[k].strip() for k in ('question','answer')):raise ValueError('empty reading QA')
                    if not isinstance(qa['evidence'],list) or any(not isinstance(e,str) or not e or e not in row['passage'] for e in qa['evidence']):raise ValueError('reading evidence not verbatim source')
                    unknown=qa['answer']=='短文没有说明，无法确定。'
                    if kind=='insufficient' and (not unknown or qa['evidence']):raise ValueError('insufficient-answer contract')
                    if not unknown and not qa['evidence']:raise ValueError('ungrounded reading answer')
                    if len(qa['question'])>180 or len(qa['answer'])>250:raise ValueError('reading QA length')
                    messages=[{'role':'user','content':'请根据短文回答问题。\n短文：'+row['passage']+'\n问题：'+qa['question']},{'role':'assistant','content':qa['answer']}]
                    if any(label in m['content'] for label in LABELS for m in messages):raise ValueError('reading marker')
                    pending.append((dict(row,id=row['id']+f'-q{j+1}'),messages,{'document_id':row['parent_document_id'],'source_document_id':row['parent_document_id'],'metadata':{'grade':row['grade'],'reading_kind':kind,'source_body_sha256':row['source_body_sha256'],'source_reference':row['source_reference'],'source_split':row['source_split'],'evidence':qa['evidence'],'same_source_parent_split_required':True,'semantic_content_independently_audited':False}}))
                for r,m,extra in pending:self.accept(r,m,extra)
            except Exception as e:self.reject(row,e)
        self.progress()
    def tools(self,rows):
        histories={};remaining={r['id']:list(r['expected_operations']) for r in rows};states={};errors={};calls={};used_ids={}
        for row in rows:
            protocol='你是小学生的学习助手。计算必须调用提供的计算工具；非计算的日常建议无需调用。所有参数必填，禁止多余键。调用时只输出单行JSON对象，键仅为call_id、name、arguments；call_id每次唯一。必须读取真实工具返回，再决定下一步；缺参数先问用户，不能猜。用户更正后使用最新值。最多调用3次。工具失败就如实说明，不能捏造结果。完成后用一句自然中文回答并停止，不输出题型标签。'
            histories[row['id']]=[{'role':'system','content':dumps({'tools':row['schemas'],'protocol':protocol})},{'role':'user','content':row['users'][0]}]
            states[row['id']]='preface' if row['family'] in (3,4) else 'solve';calls[row['id']]=0;used_ids[row['id']]=set()
        for turn in range(6):
            active=[r for r in rows if states[r['id']]!='done' and r['id'] not in errors]
            if not active:break
            requests=[(r['id']+f':s{turn+1}',histories[r['id']]) for r in active]
            for row,result in zip(active,self.generate(requests,160)):
                ident=row['id'];text=result['raw_text'];history=histories[ident]
                try:
                    basic(text,result['finish_reason']);history.append({'role':'assistant','content':text})
                    if states[ident]=='preface':
                        if text.lstrip().startswith('{'):raise ValueError('called tool before user supplied/corrected data')
                        if row['family']==3 and not any(x in text for x in ('每本','单价','一本','价格','多少钱')):raise ValueError('missing parameter not requested')
                        history.append({'role':'user','content':row['users'][1]});states[ident]='solve';continue
                    if text.lstrip().startswith('{'):
                        call=json.loads(text)
                        if call.get('call_id') in used_ids[ident]:raise ValueError('reused call id')
                        if calls[ident]>=3:raise ValueError('excess calls')
                        result_value=execute(row,call,remaining[ident]);used_ids[ident].add(call['call_id']);calls[ident]+=1
                        history.append({'role':'tool','tool_call_id':call['call_id'],'name':call['name'],'content':dumps(result_value)})
                    else:
                        if remaining[ident]:raise ValueError('final before required real tool execution')
                        if row['family']==6:
                            if not any(x in text for x in ('失败','不可用','无法','没能','未能','暂时','没有查到')) or re.search(r'\d+\s*元',text):raise ValueError('fabricated success after tool failure')
                        elif row['family']==5:
                            if calls[ident] or not any(x in text for x in ('归还','守约','按时','还书','约定')):raise ValueError('unnecessary tool or irrelevant advice')
                        else:
                            match=re.search(r'(-?\d+(?:\.\d+)?)\s*元',text)
                            if not match or float(match.group(1))!=row['expected']:raise ValueError('wrong tool-grounded final answer')
                        states[ident]='done'
                except Exception as e:errors[ident]=str(e)
        for row in rows:
            try:
                ident=row['id']
                if ident in errors:raise ValueError(errors[ident])
                if states[ident]!='done':raise ValueError('tool chain incomplete')
                wire=histories[ident];messages,mapping=adapt_wire(wire)
                if restore_wire(messages,mapping)!=wire:raise ValueError('lossy tool adapter')
                self.accept(row,messages,{'wire_messages':wire,'metadata':{'adapter':'lossless-go-carriers-v1','adapter_map':mapping,'offline_simulation':True,'actual_tool_calls':calls[ident],'tool_execution_checked':True,'semantic_content_independently_audited':False}})
            except Exception as e:self.reject(row,e)
        self.progress()
    def run(self):
        self.verify();self.load()
        order=('reading','dialogue','knowledge','tools','cot')
        rows={k:[json.loads(x) for x in (self.root/'inputs'/f'{k}.jsonl').read_text(encoding='utf-8').splitlines()] for k in order}
        # Pilot outputs are retained, never regenerated; each frozen row attempted once.
        handlers={'reading':self.reading,'dialogue':self.dialogues,'knowledge':lambda r:self.singles(r,'knowledge'),'cot':lambda r:self.singles(r,'cot'),'tools':self.tools}
        for kind in order:
            self.state['phase']='pilot:'+kind;handlers[kind](rows[kind][:8])
        self.state['pilot_finished_at']=now();self.state['pilot_accepted']=dict(self.accepted);self.progress()
        if any(self.accepted.get(k,0)==0 for k in ('reading','user_state','knowledge','tools','cot')):raise ValueError('a pilot capability accepted zero rows; inspect before bulk')
        for kind in order:
            self.state['phase']='bulk:'+kind
            for pos in range(8,len(rows[kind]),64):handlers[kind](rows[kind][pos:pos+64])
        self.state.update(finished_at=now(),phase='complete');self.progress('complete')
    def finish(self):
        self.raw.close();self.good.close();self.bad.close()
        manifest={**self.state,'output_files':{p.name:{'sha256':sha(p),'bytes':p.stat().st_size} for p in self.out.glob('*.jsonl')},'final_student_encoding_checked':False,'global_train_eval_split_checked':False,'final_training_admission':False}
        put(self.root/'result-manifest.json',manifest)
        print('finished_at='+self.state.get('finished_at',self.state.get('stopped_at',now())),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--model',type=Path,required=True);p.add_argument('--batch',type=int,default=64);a=p.parse_args()
    r=Runner(a)
    def stop(*_):r.stop=True
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    try:r.run()
    except BaseException as e:
        r.state.update(stopped_at=now(),error=str(e),traceback=traceback.format_exc());r.progress('stopped' if isinstance(e,InterruptedError) else 'failed');raise
    finally:r.finish()
if __name__=='__main__':main()
