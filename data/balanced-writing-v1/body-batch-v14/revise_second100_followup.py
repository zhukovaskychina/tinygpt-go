import csv,json,pathlib
B=pathlib.Path(__file__).parent
r=list(csv.DictReader((B/'cards.1301-1400.revised-v1.tsv').open(encoding='utf8'),delimiter='\t'));x=r[19]
y=dict(x,title='妈妈常戴的宽边发箍',content_brief='妈妈的宽边发箍外面包着素色软布，内侧能摸到细细的齿。她梳好头发后戴上，两侧头发随手理齐，我看过又把另一只放回盒里，写弧形、布面与早晨熟悉的装扮。')
assert 40<=len(y['content_brief'])<=90;r[19]=y
with (B/'cards.1301-1400.revised-v2.tsv').open('x',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=r[0].keys(),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(r)
with (B/'1301-1400.followup-revisions.actual1.jsonl').open('x',encoding='utf8') as f:f.write(json.dumps(dict(sequence=1320,before=x,after=y,reason='最终近邻显示纸蛋托配纸球仍与旧0236具体全文相同，改为不同用途的发箍观察。'),ensure_ascii=False,sort_keys=True)+'\n')
