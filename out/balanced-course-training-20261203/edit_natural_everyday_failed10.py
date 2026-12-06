"""Explicit editorial versions of failed teacher trajectories; never rewrite the raw."""
import pathlib,json,hashlib,difflib
B=pathlib.Path('data/stepwise-dialogue-course-v1/natural-everyday16-v1');P=B/'actual-rolling-full-review-input-v1/all16.rolling-full-review.input.jsonl';R=B/'independent-rolling-review-v1/scene-reviews.actual16.jsonl';H=lambda s:hashlib.sha256(s.encode()).hexdigest();F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();canonical=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'));read=lambda p:[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
assert F(P)=='e91491e6f538d77dfe66b8420f0020ab8185b25c8beb0064dd54c507310a5466';assert F(R)=='aaed690be6a9c0b7a60be91ea427670647d18fd78ee07ceec8b48102084fa7dd';A=read(P);rs={r['scene_number']:r for r in read(R)}
C={
3:{1:'想一起玩却没玩成，可能会有点失落。你也可以先自己跳一会儿，再看看哪天两个人都想一起玩。',3:'“明天你有空、也想活动的时候，我们一起跳绳，好吗？”',4:'“明天有空一起跳绳吗？”'},
6:{2:'留一支自己用、借一支给他，这样安排很合适。',4:'“这支笔借给你用，我还留着一支呢。”'},
7:{2:'可以连成一句：“树叶落在长椅上，长椅上空无一人。”',3:'那就保留这些未知，不补颜色，也不猜是谁放的，只写你给出的两句信息。',4:'树叶落在长椅上，长椅上空无一人。'},
9:{6:'今晚先洗漱，若还方便就读几页故事书。要是已经晚了就留到明天，不为读书推迟睡觉。'},
10:{2:'被大家看着的感觉让你发慌，不必一下子把整段都练好。我们可以先想一个很短的开头。',3:'开头可以先从画面说起，你画的是什么呢？',4:'可以从这幅想象画的内容说起：“我画了一艘在夜空里航行的小船。”',6:'大家看，我画了一艘在夜空里航行的小船。'},
11:{4:'那就让你们都参与搭房子，涂色等搭好后再商量，怎么样？'},
12:{5:'好，把刚才雨滴落下的那段改掉：窗外还没有下雨，小猫和小松鼠只是看着树叶，猜它也许能挡雨，还没有试过。'},
13:{2:'你在意的是自己这次没投进，不是别人笑话你。先允许自己失落一会儿，不用立刻逼自己投中。',4:'嗯，不用保证下次一定进球。你现在可以先坐着歇一会儿，等心情平稳再决定下一步。',5:'那就先歇着，等心情平稳后再请老师看看你的动作。',6:'先让心情慢慢平稳下来，再请老师看看动作。'},
14:{6:'姐，谢谢你陪我找到了书签。下次你要找东西，我也愿意来帮忙。'},
15:{1:'今天轮到你照顾班里的小盆栽啦。你准备怎样照顾它？',2:'单凭这个猜想，还不能确定昨天有没有浇。可以先确认一下情况。',3:'老师告诉你昨天浇过，并让你先摸摸盆土、再看情况。那就先照这个步骤来，不急着多浇。',4:'明白，你还没摸盆土，也没有再浇水。接下来可以先做老师说的观察。',5:'对，“昨天没人浇”只是你原来的猜想，还不是你亲眼看到的情况。',6:'你猜的是“昨天没人浇”；老师告诉你的是“昨天已经浇过”。你目前还没摸土，也没有再浇。'}
}
assert set(C)=={r['scene_number'] for r in rs.values() if not r['strict_all_turns_correct']};out=[]
for n,changes in C.items():
 x=A[n-1];old=x['actual_candidate']['messages'];new=[dict(m) for m in old];ops=[]
 for turn,answer in changes.items():
  index=2*turn-1;assert new[index]['role']=='assistant' and answer!=old[index]['content'];ops.append(dict(assistant_turn=turn,message_index=index,before=old[index]['content'],before_sha256=H(old[index]['content']),after=answer,after_sha256=H(answer)));new[index]['content']=answer
 assert [m for m in new if m['role']=='user']==[m for m in old if m['role']=='user'];assert len(new)==len(old)
 assert not any(tag in m['content'] for m in new for tag in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'))
 out.append(dict(id=x['trajectory_id'],scene_number=n,source_trajectory=x['source_trajectory'],source_trajectory_sha256=x['source_trajectory_sha256'],source_review_input_file=str(P),source_review_input_sha256=F(P),source_rolling_teacher_raw_file=x['raw_file'],source_rolling_teacher_raw_sha256=x['raw_file_sha256'],original_messages=old,original_messages_canonical_sha256=H(canonical(old)),messages=new,messages_canonical_sha256=H(canonical(new)),assistant_edits=ops,changed_assistant_turns=sorted(changes),original_independent_review_file=str(R),original_independent_review_file_sha256=F(R),original_substantive_failed_turns=rs[n]['failed_substantive_turns'],original_boundary_failed_turns=rs[n]['response_boundary_failed_turns'],editorial_scope='fix known content/request failures plus explicit clarity improvements; extra edits are not extra original failure counts',editor='root AI; also source-user author, not independent approver',origin='explicit editorial dialogue; no new teacher inference or successful rolling claim',original_teacher_input_chain_applies_only_to_original=True,final_edited_history_not_regenerated_by_teacher=True,full_message_diff=''.join(difflib.unified_diff(json.dumps(old,ensure_ascii=False,indent=2).splitlines(True),json.dumps(new,ensure_ascii=False,indent=2).splitlines(True),fromfile='unchanged-teacher-rolling',tofile='root-editorial-dialogue')),independent_semantic_review_pass=False,student_encoder_pass=None,split='construction-opened; final group split pending',training_ready=False,deployment=False,new_scene_count=0))
assert len(out)==10;D=B/'root-editorial-failed10-v1';D.mkdir();p=D/'dialogues.actual10.edited-candidate.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf-8');(D/'manifest.json').write_text(json.dumps(dict(scenes=10,new_scenes=0,changed_assistant_replies=sum(len(x['assistant_edits']) for x in out),source_input_sha256=F(P),source_review_sha256=F(R),sha256=F(p),retries_or_teacher_calls=0,independent_review_complete=False,formal_training_ready=0),indent=2),encoding='utf-8');print(F(p),sum(len(x['assistant_edits']) for x in out))
