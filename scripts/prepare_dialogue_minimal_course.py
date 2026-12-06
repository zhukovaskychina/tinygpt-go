"""Small, substantively varied minimal dialogue pilot and source-traced edits."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(v):return hashlib.sha256(canonical(v).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def strict_json(text):
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError('duplicate JSON key')
            d[k]=v
        return d
    return json.loads(text,object_pairs_hook=pairs)

EVENTS={
 '借书归还':['孩子忘了保留借书单，不知道归还期限，想问清楚。','孩子先记成周五，后来看到单子是周四，讨论提醒方法。','借来的书被水弄湿，孩子想如实说明并问补救办法。','同学借走孩子借来的图书尚未还，孩子想礼貌提醒并承担归还责任。','孩子发现借书时书页已经破了，不知道怎样说清看到的情况而不猜是谁弄的。'],
 '合作画画':['孩子忘带胶水，同桌也没带，讨论借用或先做别的部分。','只有蓝色纸，朋友希望做红色主题，商量能保留什么。','一个人想画森林，另一个人想画太空，需要先听理由。','原本要画整个校园，但展示时间缩短，只能选一小部分。','展板材料少了一张，孩子想保留自己画的小树也尊重同伴选择。'],
 '道歉与误会':['孩子不小心折断同桌橡皮，想如实道歉并商量补偿。','答应参加朋友的球赛却忘了提前通知，想说明真实原因，不编借口。','误以为同学没还铅笔，后来在自己书包里找到了。','排练时打断同学发言，孩子想道歉并让对方重新说完。','做卡片弄脏桌面，孩子愿意自己清理，但还需要问清清洁物品在哪。'],
 '课堂发言':['孩子想讲一次种豆子的观察，担心忘了先后顺序。','孩子读课文时漏了一句，想请老师允许再读一次。','孩子不懂老师说的要求，但不知道怎样问得具体。','孩子原想介绍足球，后来改成讲跳绳，要更新发言开头。','孩子要给低年级同学讲校园图书角，想把长句说短一点。'],
 '校园观察':['孩子看到窗边叶子比前一天少，不知道原因，只能先记录看到的现象。','课间发现花盆旁边有水，孩子想问老师而不先猜是谁弄的。','孩子记录的是下雨前的天空，后来纠正说其实已经开始下雨。','孩子想把操场上的声音写进日记，请学习伙伴追问具体听到了什么。','孩子看到两只小鸟停在树上，只想讲看到的事，不给鸟编想法。'],
 '礼貌邀请':['孩子想邀请新同学一起拼图，不知道对方喜不喜欢，需要先问。','朋友拒绝参加画画活动，孩子想尊重对方并换个不勉强的说法。','孩子想请同桌借盒彩笔，答应只借蓝色那一支，后来改成绿色。','孩子的邀请话太长，想保留时间和地点把它说短。','孩子要给长辈写邀请便条，想从给同学的口吻改得礼貌些。'],
 '课后安排':['孩子只有一小段时间，想先整理明天必须交的作业，再留出休息。','孩子原计划去操场，后来下雨，想问家长是否能换成室内活动。','孩子想自己收拾书包，但不确定明天要带什么，先查课程表。','孩子答应陪妹妹拼图，又有作业没完成，想如实商量时间。','孩子想保持读书习惯，发现原定时间总被家务打断，讨论调整。'],
 '表达感谢':['孩子收到奶奶做的蓝色书签，想具体说出喜欢哪个细节。','同学帮孩子找回作业本，孩子想谢谢对方而不是夸大经过。','爸爸提醒孩子带雨衣，孩子先记成妈妈，随后纠正。','孩子想感谢值日伙伴收好材料，并把自己的感谢话说得简短。','孩子做了一张卡片送老师，只想写亲眼经历的一件帮助。']}
SYSTEM='创作完整的小学自然对话。只输出合法JSON turns数组，每个元素恰含user、assistant两个字符串，先user后assistant。只写口语原句，不加“孩子：”“学习伙伴：”等前缀。事件必须在正文中交代；只能文字建议，不声称操作手机或已经办事。每句不超过60字。'


def make_job(task,system,prompt,metadata,temp=0,maximum=2000):
    h=digest({'system':system,'prompt':prompt})
    return {'id':task+'-'+h[:24],'task':task,'system':system,'prompt':prompt,'temperature':temp,'max_new_tokens':maximum,'metadata':dict(metadata,input_sha256=h)}


def prepare(out,raw_path,source_jobs):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);jobs=[];contexts=[]
    for topic,events in EVENTS.items():
        for n,event in zip(range(2,7),events):contexts.append((topic,n,event))
    contexts.extend([('共同讲述',8,'孩子讲述帮同学修复手工作品的过程，中途纠正先后顺序，最后想把经过讲清楚。'),
      ('修改便条',8,'孩子为图书角写通知，后来时间和地点各更新一次，反复润色但保持最新信息。'),
      ('倾听与澄清',8,'孩子先说朋友没有等自己，后来解释是自己约错地点，讨论怎样把误会说清楚。'),
      ('尊重不同选择',8,'小组有不同的表演想法，孩子说明材料限制并补充有人不愿上台，商量不强迫的分工。')])
    for index,(topic,n,event) in enumerate(contexts):
        skeleton=json.dumps({'turns':[{'user':f'第{i}轮发言','assistant':f'第{i}轮回应'} for i in range(1,n+1)]},ensure_ascii=False,separators=(',',':'))
        prompt=f'写{n}轮完整对话，恰好{n}对。事件：{event}后续有自然追问、补充或纠正，避免反复重述全部前文。只输出：'+skeleton
        jobs.append(make_job('dialogue-minimal-course',SYSTEM,prompt,{'scene_plan_id':f'visible-event-{index:03d}','topic':topic,'event':event,'expected_pairs':n,
          'output_schema':'turns-only-user-first-v1','semantic_and_history_review_required':True},0,2400 if n==8 else 2000))
    originals={r['id']:r for r in map(json.loads,Path(source_jobs).open(encoding='utf-8'))};edited=[];ledger=[];post=[];counts=Counter()
    for raw in map(json.loads,Path(raw_path).open(encoding='utf-8')):
        record={'source_job_id':raw['job_id'],'source_raw_sha256':digest(raw)}
        try:
            body=strict_json(raw['raw_text']);pairs=body['turns']
            if not isinstance(pairs,list) or not all(isinstance(p,dict) and set(p)=={'user','assistant'} and all(isinstance(v,str) and v.strip() for v in p.values()) for p in pairs):raise ValueError('incomplete turn pairs')
            expected=originals[raw['job_id']]['metadata']['expected_pairs']
            if len(pairs)!=expected:raise ValueError('wrong exact pair count')
            cleaned=[];changes=[]
            for i,pair in enumerate(pairs,1):
                new={}
                for role,text in pair.items():
                    import re
                    revised=re.sub(r'^(?:孩子(?:在手工课上说|继续说|总结)?|学习伙伴(?:回答|建议|赞同)?)[：:]','',text)
                    if revised!=text:changes.append({'turn':i,'role':role,'before':text,'after':revised,'reason':'去掉二重角色叙述前缀，保留口语正文'})
                    new[role]=revised
                cleaned.append({'user':new['user'],'assistant':new['assistant']})
            jid=raw['job_id']
            replacements={}
            if 'first_pair-t0-' in jid:replacements[0]='先看看借书单或询问工作人员，确认真正的归还日期。再请家长帮你按那个日期做提醒。'
            elif 'first_pair-t08-' in jid:replacements[0]='先查看借书单上的期限；如果没写清楚，可以问工作人员。确认日期后再记在日历上。'
            elif 'whole5-t0-' in jid:replacements[2]='可以请家长陪你打开日历或提醒功能，记下确认的周四和时间。我可以继续用文字指导你梳理步骤。'
            elif 'continue_pair-t0-' in jid:replacements[0]='交接位置和手势先向体育老师问清楚，按老师的示范练习，不要自己猜接棒的位置。'
            elif 'continue_pair-t08-' in jid:replacements[0]='先按体育老师的示范把交接配合练熟。跑步方法也请老师结合你的情况指导，别为了快而推挤同伴。'
            elif 'whole3-t08-' in jid:replacements[2]='你可以把“带胶水”写在那张便利贴上。希望这次作品顺利，也希望下次提醒能帮到你。'
            for i,new in replacements.items():
                before=cleaned[i]['assistant'];cleaned[i]['assistant']=new;changes.append({'turn':i+1,'role':'assistant','before':before,'after':new,'reason':'去掉未知期限/设备控制暗示/未经核验体育知识，或使回复引用真实可见前文'})
            if 'continue_pair' in jid:
                context=json.loads(Path('data/legacy-reviewed-course-v1/dialogue-minimal-diagnostic-v1/manifest.json').read_text(encoding='utf-8'))['source_context_exact_pairs'];cleaned=[{'user':p['user'],'assistant':p['assistant']} for p in context]+cleaned
            ms=[{'role':role,'content':p[role]} for p in cleaned for role in ('user','assistant')]
            scene_group=originals[jid]['metadata']['input_sha256'];r={'id':'edited-dialogue-'+digest(ms),'capability':'chat','subject':'language_dialogue','category':'synthetic-dialogue-edited',
              'messages':ms,'turn_pairs':cleaned,'source_job_id':jid,'source_job_sha256':digest(originals[jid]),'source_raw_sha256':digest(raw),
              'source_scene_group':scene_group,'source_expected_pairs':expected,'actual_pairs':len(cleaned),'edit_diff':changes,
              'synthetic':True,'review_status':'PENDING_INDEPENDENT_SEMANTIC_AND_DEPENDENCY_REVIEW','training_ready':False}
            edited.append(r);record.update(status='EDITED_CANDIDATE_NOT_TRAINING_READY',candidate_id=r['id'],actual_pairs=len(cleaned),changes=len(changes));counts['structured_originals']+=1
            annotation_system='只审下面完整对话是否真正利用历史。找后续assistant必须依赖更早user信息的一处，逐字引用那条user原文。若没有就返回空links，不要捏造。只输出合法JSON。'
            annotation_prompt='正文：'+json.dumps({'turns':cleaned},ensure_ascii=False,separators=(',',':'))+'输出格式：'+json.dumps({'links':[{'assistant_turn':2,'history_turn':1,'quote':'原user连续文字','why':'后续回答为何需要此前信息'}],'summary':'一句概括'},ensure_ascii=False,separators=(',',':'))
            post.append(make_job('dialogue-posthoc-dependency',annotation_system,annotation_prompt,{'candidate_id':r['id'],'candidate_sha256':digest(r),'actual_pairs':len(cleaned),'source_scene_group':scene_group},0,1200))
        except (ValueError,KeyError,TypeError) as e:record.update(status='REJECTED',reason=str(e));counts['rejected_raw']+=1
        ledger.append(record)
    for filename,values in [('generation.jobs.jsonl',jobs),('edited.candidates.jsonl',edited),('posthoc-dependency.jobs.jsonl',post),('diagnostic-curation.ledger.jsonl',ledger)]:
        with (out/filename).open('x',encoding='utf-8',newline='\n') as f:
            for r in values:f.write(canonical(r)+'\n')
    manifest={'schema':'minimal-dialogue-course-pilot-v1','generation_jobs':len(jobs),'planned_N':dict(Counter(n for _,n,_ in contexts)),
      'source_diagnostic_raw_sha256':sha(raw_path),'structured_raw_counts':dict(counts),'edited_candidates':len(edited),
      'edited_original_scene_groups':len({r['source_scene_group'] for r in edited}),'posthoc_jobs':len(post),
      'limits':'7 edited outputs are references/derivatives of 4 diagnostic inputs, not 7 independently authored source scenes; no final semantic/history pass yet',
      'training_ready':False,'full_20000_dispatched':False,'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()}}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(canonical(manifest));return manifest

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--raw',type=Path,default=Path('out/balanced-course-training-20261203/teacher-pilot-v4/dialogue-minimal-v1.raw.jsonl'));p.add_argument('--jobs',type=Path,default=Path('data/legacy-reviewed-course-v1/dialogue-minimal-diagnostic-v1/jobs.jsonl'))
    a=p.parse_args();prepare(a.out,a.raw,a.jobs)
