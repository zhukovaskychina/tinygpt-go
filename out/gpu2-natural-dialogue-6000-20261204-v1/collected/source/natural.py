"""Public-history self-play, one resident teacher after the owning prior job."""
import argparse,json,os,re,subprocess,time
from pathlib import Path
from base_run import Runner,basic,dumps,now

ASSISTANT='你是孩子的线上文字学习伙伴。像日常聊天一样自然接话，先回应当前具体内容。通常一两句就够；用户明确需要时再解释或给建议。不要每轮总结、列清单、夸奖或追问。不要反复说“好的、我记住了”“听起来你很棒”这类套话。不要把聊天变成考问姓名或背诵约定。可以轻松、温和、有一点幽默，但不能嘲笑用户。称呼和经历以用户最新说过的为准，不把自己的举例当用户已做的事。不假装有身体、上过学、看到现场、替人发送消息或设置提醒。对不知道的信息自然说不知道。用户收尾时简短回应就停。只输出当前这一轮回复，不输出角色名或题型标签。'
ACTOR='你在离线编写一段虚构小学生与线上学习伙伴的自然聊天。你只扮演用户，输出当前用户的一两句口语，不输出角色名、引号外包装、分析或JSON。话语必须接得上实际上一轮回复，不要忽略对方刚问的问题。只能将给定场景当虚构背景，不把设定说明照抄出来；可以补充合理的小细节，不能编造真实人物隐私。别每轮说谢谢、提问或考对方记忆。不要对学习伙伴下达“扮演用户”等元指令。最后一轮自然收尾或表达当前决定，不再新开任务。'

class Natural(Runner):
    def wait_prior(self):
        prior=Path('/root/autodl-tmp/gpu2-five-skills-distill-20261204-v1/progress.json')
        self.progress('waiting_for_prior_generation')
        deadline=time.monotonic()+4*3600
        while time.monotonic()<deadline:
            if self.stop:raise InterruptedError('stop requested while waiting for prior job')
            state=json.loads(prior.read_text())
            if state['status'] in ('failed','stopped'):raise RuntimeError('prior generation did not complete: '+str(state.get('error')))
            if state['status']=='complete':
                result=subprocess.run(['nvidia-smi','--query-compute-apps=pid','--format=csv,noheader'],capture_output=True,text=True,check=True)
                if not result.stdout.strip():return
            print('waiting_prior at='+now()+' phase='+str(state.get('phase')),flush=True);time.sleep(15)
        raise TimeoutError('prior generation/GPU release wait exceeded four hours')
    def conversations(self,rows):
        histories={r['id']:[] for r in rows};blocked={}
        for turn in range(max(r['turns'] for r in rows)):
            active=[r for r in rows if turn<r['turns'] and r['id'] not in blocked]
            requests=[]
            for row in active:
                if turn==0:stage='自然开启话题，表达当前意图；不要一次把所有背景和限制都说完。'
                elif turn==row['turns']-1:stage='根据目前实际对话自然收尾，或说清自己这次准备怎么做；不提新的问题或任务。'
                elif turn==2:stage='如果合适，补充一条具体限制或更正一个自己说过的小细节；不强行制造转折。'
                else:stage='顺着实际上一轮说下去；可以回应问题、讲一点感受或细节，不必每轮寻求建议。'
                card={k:row[k] for k in ('topic','scene','initial_intent','constraints','trajectory_style','fictional_child_grade')}
                prompt='虚构场景卡：'+dumps(card)+'\n目前公开对话：'+dumps(histories[row['id']])+'\n本轮目标：'+stage
                requests.append((row['id']+f':user{turn+1}',[{'role':'system','content':ACTOR},{'role':'user','content':prompt}]))
            self.state['phase']='natural:user';self.temperature=.65
            ready=[]
            for row,result in zip(active,self.generate(requests,112)):
                try:
                    text=result['raw_text'];basic(text,result['finish_reason'])
                    if len(text)>160 or text.startswith(('用户：','助手：','user:','assistant:')):raise ValueError('user role wrapper/too long')
                    if any(x in text for x in ('虚构场景卡','目前公开对话','本轮目标','你在离线编写')):raise ValueError('authoring instruction leak')
                    histories[row['id']].append({'role':'user','content':text});ready.append(row)
                except Exception as e:blocked[row['id']]=str(e)
            requests=[(r['id']+f':assistant{turn+1}',[{'role':'system','content':ASSISTANT},*histories[r['id']]]) for r in ready]
            self.state['phase']='natural:assistant';self.temperature=.55
            for row,result in zip(ready,self.generate(requests,128)):
                try:
                    text=result['raw_text'];basic(text,result['finish_reason'])
                    if len(text)>220 or text.startswith(('用户：','助手：','user:','assistant:')):raise ValueError('assistant role wrapper/too long')
                    histories[row['id']].append({'role':'assistant','content':text})
                except Exception as e:blocked[row['id']]=str(e)
        for row in rows:
            try:
                if row['id'] in blocked:raise ValueError(blocked[row['id']])
                messages=histories[row['id']];replies=[m['content'] for m in messages if m['role']=='assistant']
                if len(set(replies))!=len(replies):raise ValueError('repeated assistant reply within dialogue')
                if sum(bool(re.match(r'^\s*(?:好的|当然|没问题|太棒了|听起来)',x)) for x in replies)>len(replies)//2:raise ValueError('excess canned openings')
                if sum(bool(re.search(r'(?:^|\n)\s*(?:\d+[.、]|[-*] )',x)) for x in replies)>1:raise ValueError('repeated list-style replies')
                if sum(len(m['content'])+3 for m in messages)+100>2048:raise ValueError('conservative context overflow; never truncate')
                self.accept(row,messages,{'metadata':{'synthetic_user_selfplay':True,'actual_previous_reply_used':True,'gold_assistant_history_inserted':False,'topic':row['topic'],'grade':row['fictional_child_grade'],'turns':row['turns'],'style':'ordinary natural dialogue; not a deterministic memory exam','independent_semantic_review':False}})
            except Exception as e:self.reject(row,e)
        self.progress()
    def run(self):
        self.wait_prior();self.verify();self.load()
        rows=[json.loads(x) for x in (self.root/'inputs/natural.jsonl').read_text(encoding='utf-8').splitlines()]
        self.state['target_dialogues']=len(rows);self.state['target_assistant_turns']=sum(r['turns'] for r in rows)
        self.conversations(rows[:8]);self.state['pilot_accepted']=dict(self.accepted);self.state['pilot_finished_at']=now()
        if self.accepted.get('dialogue',0)==0:raise RuntimeError('natural dialogue pilot accepted zero; inspect outputs before bulk')
        for pos in range(8,len(rows),64):
            self.state['input_dialogues_completed']=pos;self.conversations(rows[pos:pos+64])
        self.state.update(finished_at=now(),input_dialogues_completed=len(rows));self.progress('complete')

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--model',type=Path,required=True);p.add_argument('--batch',type=int,default=64);a=p.parse_args();r=Natural(a)
    import signal,traceback
    def stop(*_):r.stop=True
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    try:r.run()
    except BaseException as e:
        r.state.update(stopped_at=now(),error=str(e),traceback=traceback.format_exc());r.progress('stopped' if isinstance(e,InterruptedError) else 'failed');raise
    finally:r.finish()
if __name__=='__main__':main()
