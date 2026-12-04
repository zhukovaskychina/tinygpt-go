import json,pathlib,hashlib,difflib
B=pathlib.Path('data/balanced-writing-v1/body-batch-v10');P=B/'501-600-paired-review-input-v1/last50.paired-review.input.jsonl'
A={x['sequence']:x for x in map(json.loads,P.read_text(encoding='utf-8').splitlines())};H=lambda s:hashlib.sha256(s.encode()).hexdigest()
C={
551:[('那些黑亮的豆子','那些黑亮的芝麻粒')],
553:[('要是太短，风一吹就看不清旁边的小池塘了；可现在这样','我不想剪得太短；可现在这样')],
554:[('虽然它永远见不到真正的太阳','虽然坐在地下客厅里看不到真正的太阳')],
563:[('“来，试试。”她招手让我上前。我穿上身，袖子刚好盖住手背，显得空荡荡的。姨妈摇摇头，又剪去一厘米，重新穿给我看。','“我来试试。”姨妈把衬衣穿上身，招手让我在旁边看。袖子刚好盖住她的手背，显得空荡荡的。她脱下衣服，又剪去一厘米，重新穿给我看。')],
568:[('剪下一段带叶的枝条递给我：“小朋友，这个好养，带回家就能活。”','剪下一棵连着走茎的小苗递给我：“小朋友，这棵小苗送给你，带回家还要用心照顾。”')],
569:[('瞬间填满了我们所在的阳台','瞬间飘到我们站着的窗边')],
571:[('铁桶里盛满了水，准备去井边提','他提着铁桶，准备去井边取水')],
572:[('那扇大衣柜的门','那扇入户木门'),('她双手背在身后，身体微微前倾','她伸手扶住门，身体微微前倾'),('李婶的脚像生了根一样，稳稳地抵住门框内侧','李婶站稳脚步，扶着门让出通道')],
576:[('因为那是露水快干的时候才有的样子','那是我当时亲眼看到的样子'),('提醒自己哪天该补上','提醒自己以后别漏掉当天的观察')],
577:[(' generations 前','许多代以前')],
578:[('对，就是少了这点‘涩’气，说明还有毛刺没去净。','对，样片没那么涩。再摸摸待加工的板子，它上面还有毛刺没去净。'),('力气用在推板上','力气用在推刨子上')],
579:[('竹席立刻变得凉爽起来','我又感到了身下竹条的凉意')],
580:[('放学铃一响，我习惯性地走到教室后门','放学回到家，我习惯性地走到家门边'),('它们并排站着，伞骨收拢得整整齐齐','三把伞并排站着，伞骨收拢得整整齐齐'),('原来设计时特意没把空间填满，就是为了方便我们随时取放。','把伞套放在这块空位，下次取用就方便了。'),('我把手里的伞放进去，听着藤条与伞柄轻微摩擦的沙沙声','我把雨伞套放进空位，轻轻碰了碰篓沿')],
581:[('“这袋子最轻，”伯父笑着说，“因为里面的种子最小，风一吹就散。”','“这袋留给下次播种用，”伯父笑着说，“到时候再拿出来。”')],
584:[('摆得齐整了，风刮不进，火才旺。','摆得齐整了，取用方便，也不挡路。')],
585:[('等太阳落山前，我再把它披回来。','等明天太阳升起前，我再把它披回来。')],
589:[('她揉着惺忪的睡眼走到窗边，一眼就看见了那封贴着绿萝的信。','她揉着惺忪的睡眼，看见信封正从窗外轻轻飘来，停在书桌左侧。'),('信纸被重新折叠，塞进另一个信封，老林知道，这份跨越时间的问候已经送达。','小雅把信纸重新折叠，塞进另一个信封，送到了老林家。读到回信，老林知道，这份跨越时间的问候已经送达。')],
591:[('“那……"','“那……”')],
593:[('第一次离开时，那位客人写道：','我试着为第一次问候想象一句话，那位客人也许会写：'),('然而，多年后的那封新问候却完全不同了。他不再提茶，而是说：','我又想象多年后的新问候，也许会有不同的滋味：'),('这一笔变化太大了。','这两句想象中的话，让我觉得时间的变化很大。'),('他不再是那个只想着回去的少年，而是一个在风雨中走过很远路的旅人。','我想，他也许已从当年想要回去的客人，变成一个走过很远路的旅人。'),('只有两行字的静静对话。','在我的想象中，就像两行文字在静静对话。')],
595:[('作者特意描写车夫的目光，“死死盯着前方那条灰扑扑的小路”，眼里只有终点集市','读到车夫只盯前路时，我仿佛看见他的目光落在一条灰扑扑的小路上，眼里只有终点集市')],
596:[('这让我想起了我家阳台上的那盆绿萝。','这让我想起了我家阳台上的那盆绿萝。每次浇过水，我凑近花盆，总能闻到湿润盆土的气味，那是熟悉的阳台味道。'),('其实，那盆薄荷并没有因为少年的忽视而枯萎，反而在邻居的关心下长得更茂盛了。','少年一直照顾着薄荷，邻居来借叶子闻香，让他发现自己的窗台也和别人有了联系。')],
598:[('这艘远处的船，也许明天才到，也许后天，但它终究会出现在视野里，不是吗？','船还在远处，多久才能靠岸，故事没有告诉我。我愿意陪着女孩，再耐心地等一会儿。')],
599:[('主角明明已经看中了新家具，那是光滑、崭新、代表未来生活的象征，但他依然没有扔掉那块带着旧痕迹的门槛。','我想起自己对新家具的喜欢，也想到故事里父亲取下旧门槛、孩子伸手描浅痕的动作。喜欢新的东西，难道就一定要丢掉旧日的记忆吗？'),('最后我决定，把笔芯换新的继续用，而把空笔身收进抽屉最深处。','最后我决定，用新钢笔写字，把旧钢笔擦干净，收进抽屉里。')],
600:[('小心翼翼地掰成几份','小心翼翼地分成几份'),('但因为他特意叮嘱大家种下去，而邻居们也真的付诸行动','但邻居们接过种子后，又真的把它们种进了新院子'),('随着种子在新土里发芽，延续到了新的地方。','也随着这两次行动，被带到了新的地方。我想象着以后种子在新土里发芽的样子。'),('当种子在新院子里破土而出时，我知道','如果以后种子在新院子里破土而出，我会觉得')]
}
assert len(C)==24
out=[]
for k,changes in C.items():
 x=A[k];t=x['body_raw'];ops=[]
 for old,new in changes:
  assert t.count(old)==1,(k,old,t.count(old));u=t.replace(old,new);ops.append(dict(old=old,new=new,count=1,before_sha256=H(t),after_sha256=H(u)));t=u
 q=x['question'];flat=''.join(t.splitlines())
 out.append(dict(sequence=k,parent_document_id=x['parent_document_id'],title=x['job']['metadata']['title'],source_card=x['job']['metadata']['content_brief'],source_job=x['job'],question=q,question_sha256=H(q),source_input_file=str(P),source_input_sha256=hashlib.sha256(P.read_bytes()).hexdigest(),source_body_raw=x['body_raw'],source_body_sha256=H(x['body_raw']),body_raw=t,body_raw_sha256=H(t),derived_single_paragraph_body=flat,derived_single_paragraph_sha256=H(flat),proposed_messages=[dict(role='user',content=q),dict(role='assistant',content=flat)],operations=ops,full_unified_diff=''.join(difflib.unified_diff(x['body_raw'].splitlines(True),t.splitlines(True),fromfile='teacher-original',tofile='root-local-editor')),author='root AI; not independent approver of this edited version',source_adaptation_disclosed=True,independent_review_pass=False,training_ready=False,deployment=False,new_parent_count=0))
D=B/'551-600-root-editor24-v1';D.mkdir();f=D/'pairs.actual24.candidate.jsonl';f.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf-8');print('24body',hashlib.sha256(f.read_bytes()).hexdigest())
x=A[597];q=x['question'];assert '反复翻看那一页' in q;q=q.replace('反复翻看那一页','把名字夹进日常账本')
x=dict(x);x.update(source_question_before_edit=x['question'],source_question_before_edit_sha256=x['question_sha256'],question=q,question_sha256=H(q),query_author='root AI; independent review required',proposed_messages=[dict(role='user',content=q),dict(role='assistant',content=x['derived_single_paragraph_body'])]);x['full_proposed_question_record']=dict(x['full_proposed_question_record'],prior_final_question=x['full_proposed_question_record']['final_question'],final_question=q,final_question_sha256=H(q),actual_body_sha256=x['body_raw_sha256'])
g=D/'query597.actual1.candidate.jsonl';g.write_text(json.dumps(x,ensure_ascii=False)+'\n',encoding='utf-8');print('1query',hashlib.sha256(g.read_bytes()).hexdigest())
