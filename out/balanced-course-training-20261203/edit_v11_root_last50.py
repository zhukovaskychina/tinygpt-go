import json,pathlib,hashlib,difflib
B=pathlib.Path('data/balanced-writing-v1/body-batch-v11');P=B/'601-700-paired-review-input-v1/last50.paired-review.input.jsonl';A={x['sequence']:x for x in map(json.loads,P.read_text(encoding='utf-8').splitlines())};H=lambda s:hashlib.sha256(s.encode()).hexdigest()
C={
652:[('为了半块饼干','为了一块饼干')],
653:[('把小鹿那声带着青草香的“哎哟”','把小鹿模仿哥哥的那声带着青草香的“哎哟”'),('我来还你的笑声啦','我来听听这里的笑声啦')],
655:[('接着，他把纸传给右边的小伙伴。第二位玩家只能添画一个具体的行动，不能改变之前的画面。','接着，他把画好的第一张纸摆在桌上，再把第二张白纸递给右边的小伙伴。第二位玩家要接着上一张画里的故事，画出一个具体行动，不改变已经说好的开头。'),('最后，第三位玩家负责补全结局','最后，第三位玩家在第三张纸上补全结局'),('最先完成三轮故事组合的队伍获胜。','大家合作完成三轮故事后，游戏结束，一起选出最喜欢的一轮再讲一遍。')],
656:[('读完这个故事，我脑海里一直浮现出爸爸那双有力的大手。','读完这个故事，我试着把自己想成学骑车的那个孩子，仿佛看见父亲那双有力的大手。'),('好像只要抓紧爸爸的手，自己就不需要用力蹬踏板了。','甚至天真地以为，只要爸爸扶着，自己就不需要用力蹬踏板了。')],
657:[('而旁边的第二棒同学，手里紧紧攥着接力棒','而等在交接区的第二棒同学，正伸出手准备接过棒子')],
658:[('踏实的是，故事里写得清清楚楚：孩子们真的在荒坡上挖了坑，把小树苗埋进土里，还轮流浇水、捉虫，整整忙活了一个春天。特别是那个总是慢吞吞的小胖，这次居然第一个跑过去扶正了歪倒的树苗，这个动作让我觉得他们真的很用心。','踏实的是，材料写得清清楚楚：孩子们在荒坡种下小树，轮流照看了整整一个春天。最后，新叶展开了，这个细节让我觉得他们的照看没有白费。')],
662:[('故事里他选择了“保护物品”，而我更希望看到“享受当下”。我觉得爱惜东西很重要，但如果因为怕弄脏而错过了看花的快乐，那新鞋的光鲜亮丽又有什么意义呢？也许下次遇到这种情况，我会先试试旧鞋，或者干脆脱掉鞋子直接踩在草地上，那样感觉会更真实、更自由吧。','他已经赤脚去看花，当然也想享受眼前的美景。我想试试另一种办法：先把新鞋放好，换上那双合脚的旧鞋再出门。这样既能爱惜新鞋，也能自在地看花。下次遇到类似的情形，我会先找找自己的旧鞋，而不是急着赤脚走出去。')],
663:[('“其实……"','“其实……”'),('但我没注意具体时间……"','但我没注意具体时间……”')],
664:[('那漫长的几分钟里，没有人在催促，也没有人嘲笑。','后来，大家不再催促，也没有人嘲笑。')],
670:[('江南岸……"','江南岸……”')],
673:[('刚抽穗的稻苗泛着嫩绿','庄稼泛着嫩绿')],
674:[('瞧见没？这叶子刚才还耷拉着脑袋，被我擦了两下，立马精神抖擞地抬起来了，跟个听话的小学生似的。','看着这叶子，我想起以前的一件趣事。那回擦叶子，我一边擦一边逗它：精神点，别再耷拉着脑袋啦，像个听话的小学生一样抬起头来。'),('“哎呀，后面那事儿……"','“哎呀，后面那事儿……”')],
676:[('在记录我刚才那个失误的页面上','在记录他自己今天没做顺那一步的页面上'),('看，我也给你画了个苦脸','看，我也给自己画了个苦脸'),('我就……"','我就……”')],
677:[('“明天就要走了……"','“明天就要走了……”')],
678:[('紧接着，我也跟着跳了进去','轮换时，一位同伴接过我手里的绳柄，我也跟着跳了进去')],
679:[('谁也不许看正面。','抽取前谁也不许看正面。')],
680:[('那是上周我在操场捡到的落叶时用的','那是上周我在操场观察捡来的落叶时用的'),('连叶面上细小的绒毛都看得一清二楚，仿佛能感觉到它们柔软的触感。','连叶面上细细的纹理都看得一清二楚。')],
683:[('“可是……"','“可是……”')],
684:[('那是刚才接我棒的小杰的声音','那是刚才把棒传给我的小杰的声音')],
685:[('林浩刚才那是为了救球才滑倒的，咱们继续比赛吧！','谁传球都有手滑的时候，咱们继续比赛吧！'),('刚才我真想接着你的话茬说下去','刚才我真想接着他们的玩笑说下去')],
686:[('“叮铃铃——"','“叮铃铃——”')],
690:[('“只要明年今天，”','“到了明年今天，”')],
691:[('填上"9 月 14 日”，又在旁边注明“午后三点，微风”。','填上“9月14日”。'),('嫩绿的卷须紧紧裹着','嫩绿的叶芽紧紧卷着')],
692:[('“阳光与蚂蚁”六个字','“阳光与蚂蚁”五个字')],
696:[('那行未完成的问句','那行留出回应空间的问句'),('那个没写完的句子','那份没有写满信纸的心意')],
697:[('开头那一段，文字像被风吹散的急雨，句子短促，全是动词：“冲”、“跨”、“喘”。','我想象着，如果把开头写成带着“冲”“跨”“喘”的短句，节奏就会像急雨一样紧促。'),('脚步变得沉稳，文字也变得绵长。','脚步变得沉稳，我想象中的叙述也变得绵长。'),('我注意到，随着速度变慢','我想象着，随着速度变慢'),('原本被忽略的细节——','我想到的细节——'),('故事没有直接说教，只是通过两段截然不同的行走节奏，让我自己悟出了“慢”的力量。','给定的两段行走经历，让我体会到一种“慢”的力量。')],
698:[('就像故事里提到的那样，主角有光鲜的台词','在我的想象里，主角有光鲜的台词'),('台词最少的“小树”','台词较少的“小树”'),('故事里没有说哪种选择更好，只是展示了两种不同的快乐方式。','故事没有说哪种选择更好。把男孩的做法和我的想法放在一起，我看到了两种不同的快乐方式。')],
699:[('还是说，应该像故事里那样，让这块木牌继续留在原地，等着下一个愿意停下脚步、认真观察的孩子？','还是先像故事里那样，把木牌留在游客服务点保管，等有人来核对认领呢？故事没有告诉我后续，我想再听听管理员会怎样处理。')]
}
notes=json.loads(pathlib.Path('out/balanced-course-training-20261203/root-v11-last50-review-notes.json').read_text(encoding='utf-8'));assert set(C)=={int(k) for k,v in notes['notes'].items() if v[0]=='minor'} and len(C)==28
out=[]
for k,changes in C.items():
 x=A[k];t=x['body_raw'];ops=[]
 for old,new in changes:
  assert t.count(old)==1,(k,old,t.count(old));u=t.replace(old,new);ops.append(dict(old=old,new=new,count=1,before_sha256=H(t),after_sha256=H(u)));t=u
 flat=''.join(t.splitlines());q=x['question'];out.append(dict(sequence=k,parent_document_id=x['parent_document_id'],title=x['job']['metadata']['title'],source_card=x['job']['metadata']['content_brief'],source_job=x['job'],question=q,question_sha256=H(q),source_input_file=str(P),source_input_sha256=hashlib.sha256(P.read_bytes()).hexdigest(),source_body_raw=x['body_raw'],source_body_sha256=H(x['body_raw']),body_raw=t,body_raw_sha256=H(t),derived_single_paragraph_body=flat,derived_single_paragraph_sha256=H(flat),proposed_messages=[dict(role='user',content=q),dict(role='assistant',content=flat)],operations=ops,full_unified_diff=''.join(difflib.unified_diff(x['body_raw'].splitlines(True),t.splitlines(True),fromfile='teacher-original',tofile='root-local-editor')),author='root AI; not independent approver of this edited version',source_adaptation_disclosed=True,source_card_all_details_pass=None,independent_review_pass=False,training_ready=False,deployment=False,new_parent_count=0))
D=B/'651-700-root-editor28-v1';D.mkdir();p=D/'pairs.actual28.candidate.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf-8');print(hashlib.sha256(p.read_bytes()).hexdigest())
