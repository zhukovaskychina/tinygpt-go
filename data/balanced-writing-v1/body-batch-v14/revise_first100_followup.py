import csv,json,pathlib
B=pathlib.Path(__file__).parent
r=list(csv.DictReader((B/'cards.1201-1300.revised-v1.tsv').open(encoding='utf8'),delimiter='\t'))
changes={1211:('会把散步走成寻声游戏的爸爸','傍晚散步时爸爸停下让我听，远处车铃响过，近处树上又有鸟叫。我先指错方向，他陪我换个站位再听，两人慢慢走到路口，写他愿意陪我认真听一会儿的样子。'),1227:('把家乡话教给同伴','同伴听我给外婆打电话，觉得一句家乡问候很有趣，请我教他说。我把意思解释清楚，慢慢示范，他也教我自己家的一句招呼，两人试着说给对方听，写声音中的亲近。'),1276:('会记住别人小习惯的舅舅','一起买早点时，舅舅先替外婆留一份软些的食物，再问我今天想尝哪一种。回去分给家人，他记得谁怕烫、谁喜欢慢慢吃，写一次普通早餐里细小的体贴。')}
out=[]
for i,x in enumerate(r,1201):
 if i in changes:
  y=dict(x,title=changes[i][0],content_brief=changes[i][1]);assert 40<=len(y['content_brief'])<=90
  out.append(dict(sequence=i,before=x,after=y,reason='实际新近邻全文复核仍见同一具体情节；替换为不同目标与行动事件，不以换称呼或物品计新。'));r[i-1201]=y
with (B/'cards.1201-1300.revised-v2.tsv').open('x',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=r[0].keys(),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(r)
with (B/'1201-1300.followup-revisions.actual3.jsonl').open('x',encoding='utf8') as f:
 for x in out:f.write(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n')
