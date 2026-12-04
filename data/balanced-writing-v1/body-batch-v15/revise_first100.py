import csv,json,pathlib
B=pathlib.Path(__file__).parent;r=list(csv.DictReader((B/'cards.1401-1500.authored.tsv').open(encoding='utf8'),delimiter='\t'))
C={
1409:('操场边留下的轮印','我读一个原创故事：孩子早到操场，看见湿地边两条轮印通向库房，画下来给朋友看，故事没说哪辆车留下。我想分清看见的线索与自己的推测，保留来历未知。','replace_same_unopened_box_ending'),
1419:('我吃饭用的一双短筷','家人给我一双长度相同的短筷，尾端画着两小片叶，握处有细细纹路。我先看两支合拢的样子，再夹盘中切好的黄瓜，写形状、触感与学着用好它的一顿饭。','replace_same_schedule_evening_pack_plot'),
1434:('他先把小船扶正','我读一个原创故事：孩子看见纸船倒了，先扶起又急着放开，船再倒下；后来与朋友托稳底部，等水面平静些才一起放手。我想比较两次行动与配合方式，谈自己的理解。','clarify_water_surface_not_ambiguous_level_phrase'),
1452:('小云把影子借给了花','童话小云路过花园，听见一朵花想在画里添一片柔灰色，便把自己的幻想小影送到纸上。花添完其他颜色，请小云取回，画中留下一处灰边，两人各看见合作的一角。','replace_same_cloud_uncertain_shape_goal'),
1465:('我把一次不愿意说了出来','小组准备把每人画的肖像贴到展示墙，我暂时不想公开自己的那张，先说明愿意贡献别的插画。同伴收回肖像换上我选的作品，写表达边界后仍能一起完成展示的一次经历。','replace_same_no_longer_host_and_help_successor_plot'),
1483:('修剪以后的小院树冠','家人陪我坐在院里，看刚修剪过的树冠露出几片天空，近处枝口与留下的叶形不同，地上已清好的地方还有碎叶。鸟从上方掠过，写仰看树枝与低看地面的空间变化。','replace_same_grape_arbor_up_flat_down_view'),
1488:('我练习时佩戴的号码布','体育课老师发给我一块可系在外衣上的号码布，布面印字清楚，带子从两侧伸出。系稳后我在队里找到同组伙伴，课后解下交回，写外形、穿戴感与一段集体练习。','replace_same_soft_sandbag_touch_throw_retrieve'),
1492:('饭桌上的小鱼筷架','家里有一只瓷小鱼筷架，背部留浅浅凹处，尾巴略翘。我摆餐具时把筷子前端搭在上面，拿起后看鱼背露出来，写釉面、形状与一顿饭前后普通的使用。','replace_same_pattern_tape_unroll_decorate_page'),
1498:('归还画册时说明一处折痕','写虚构归还便条：今天已当面把向小舟借的画册还给他，借看时不慎把封角压出新折痕，说明情况并致歉，愿一起商量怎样修整；称呼小舟，署名小禾，日期9月28日。','replace_same_all_returned_remove_paper_tabs'),
1500:('给朋友的画作使用回信','写虚构回信：小禾想把我两张画都用于班级展，我同意展出小猫图，旅行图只借他个人翻看，课后把两张当面交给他；称呼小禾，署名小舟，日期10月1日，尚未交出。','replace_same_cannot_attend_family_trip_reply')}
ed=[]
for i,x in enumerate(r,1401):
 if i not in C:continue
 title,brief,why=C[i];y=dict(x,title=title,content_brief=brief);assert 40<=len(brief)<=90
 ed.append(dict(sequence=i,before=x,after=y,reason=why,independent_review=False));r[i-1401]=y
with (B/'cards.1401-1500.revised-v1.tsv').open('x',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=r[0].keys(),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(r)
with (B/'1401-1500.bounded-revisions.actual10.jsonl').open('x',encoding='utf8') as f:
 for x in ed:f.write(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n')
assert len(ed)==10
