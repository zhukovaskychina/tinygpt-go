import csv,json,pathlib
B=pathlib.Path(__file__).parent;r=list(csv.DictReader((B/'cards.1501-1600.authored.tsv').open(encoding='utf8'),delimiter='\t'))
C={
1503:('我们用一片叶子做了个小约定','同桌和我都喜欢一片自然落叶的花纹，便各在自己的纸上画一遍，再把叶放到班级共用观察盘。下个课间去看时两人各说哪道纹最像自己的画，写共同喜欢而不争拿走的经历。','replace_same_temporary_safekeeping_return_plot'),
1529:('我试着把球拍放下再听','练习发球时我一边摆弄球拍一边听同伴提醒，漏了后半句。后来把拍放在身边稳处，先请他重说再试，写知道自己没听全、重新把注意力交给别人的一次普通练习。','replace_same_wait_watch_others_then_own_attempt_plot'),
1533:('妈妈也在小镇拐错了一次','随家人在虚构小镇散步，妈妈原以为路口通花园，走到小店前才发现不是。向店主问清后我们一起回到原路，我记住刚经过的树，写大人也会弄错方向与重新找路的小插曲。','replace_same_tired_travel_stop_sightseeing_slow_walk'),
1537:('会把秘密惊喜藏在嘴角的朋友','朋友给自己编的故事画新封面，让我等他翻开再猜多了什么。我看他嘴角一直往上翘，揭开才见给我添的小角色，写努力忍住不先说、又盼人看见的神情与交流。','replace_same_proud_dance_recount_gesture_plot'),
1540:('有时会被自己逗笑的爸爸','爸爸给家人讲一件早晨坐错椅子的小糊涂，还没讲完自己先笑得停一会儿。我追问后来怎样，他摆手缓缓再说，写一本正经开始、讲着讲着笑起来的声音与动作。','replace_same_father_conflict_hear_details_revise_judgment'),
1544:('雨后家门外的自行车棚','雨停后随家人经过车棚，棚沿仍滴水，里面车座有的罩着布，有的被大人擦干。近处车轮排成一列，外面湿路映天，写从棚边固定站位看到的遮与露、干与湿。','replace_same_swimming_hall_outside_wait_scene'),
1573:('比赛后愿意先抱抱队友的人','校园球赛后我有点失落，同学先问我能不能抱一下，我们轻拍背后才谈最后一次配合。我仍难过，却愿意说出刚才的感受，写他先留意伙伴的神情与一句普通问话。','clarify_narrator_is_upset_teammate_two_actors'),
1589:('家里一只小小的铜铃','这只铜铃挂在家里门内细绳上，圆口朝下，里面有一根小铃舌。我轻扶绳摇一下再停住，听短短声音渐弱，写外形、金属表面的光与安静下来后的房间。','replace_same_clear_folder_artworks_take_out_check'),
1591:('我用来接落花的小纱筛','家人淘汰的小纱筛已经洗净晾干，细网绷在圆框中。我把几片自然落花放上，轻轻托着看花瓣与透过的光，写框边、网孔和一次普通观察，不把落花当仍在生长。','replace_same_rice_measure_cup_marks_pour_put_back'),
1597:('画里的瀑布找到了落脚处','童话画里的瀑布流到纸边总要停住，想有一处能舒展的池塘。画家在画下方接一张纸添池，瀑布顺着新线落进幻想水面，与池边小草问好，从此这一幅画有了完整的去处。','replace_same_calendar_old_page_keeps_memory_new_page_turns')}
e=[]
for i,x in enumerate(r,1501):
 if i not in C:continue
 title,brief,why=C[i];y=dict(x,title=title,content_brief=brief);assert 40<=len(brief)<=90
 e.append(dict(sequence=i,before=x,after=y,reason=why,independent_review=False));r[i-1501]=y
with (B/'cards.1501-1600.revised-v1.tsv').open('x',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=r[0].keys(),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(r)
with (B/'1501-1600.bounded-revisions.actual10.jsonl').open('x',encoding='utf8') as f:
 for x in e:f.write(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n')
assert len(e)==10
