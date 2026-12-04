import csv,json,pathlib
B=pathlib.Path(__file__).parent;r=list(csv.DictReader((B/'cards.1501-1600.revised-v1.tsv').open(encoding='utf8'),delimiter='\t'));x=r[88]
y=dict(x,title='一张摊开的蛋糕纸托',content_brief='家人从点心用的纸托中拿一只未使用的给我看，圆底外面围着一圈细褶。我沿折纹轻轻放平，再拢起边缘，看两种形状与纸面花纹，写掌心里普通包装的开合和触感。')
assert 40<=len(y['content_brief'])<=90;r[88]=y
with (B/'cards.1501-1600.revised-v2.tsv').open('x',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=r[0].keys(),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(r)
with (B/'1501-1600.followup-revisions.actual1.jsonl').open('x',encoding='utf8') as f:f.write(json.dumps(dict(sequence=1589,before=x,after=y,reason='变化后的实际近邻显示铜铃摇动至安静的具体观察与旧1051相同，替换为不同结构与动作的纸托。'),ensure_ascii=False,sort_keys=True)+'\n')
