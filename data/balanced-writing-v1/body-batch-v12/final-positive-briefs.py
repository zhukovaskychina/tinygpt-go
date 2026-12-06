import csv,json,pathlib
B=pathlib.Path(__file__).parent;C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
r=list(csv.DictReader((B/'cards.801-900.revised-final-v2.tsv').open(encoding='utf8'),delimiter='\t'))
changes={837:('弹簧和张开的两片','弹簧和两片夹口'),848:('不把他写成样样熟练','留意他接任务时的小犹豫和同伴的回应'),849:('不假托具体真实方言词或词源','以动作话语写祖孙间的交流'),851:('不用大道理代替细节','让具体等待带出他的态度'),874:('不需要编馆藏知识来撑场面','把注意力留在眼前的休息场面'),888:('不把沉默等同于没有想法','写他怎样用新发现理解同伴'),894:('不替活动编官方规模','留意自己参与其中时最难忘的一处')}
log=[]
for i,(a,b) in changes.items():
    x=r[i-801];before=dict(x);assert a in x['content_brief'];x['content_brief']=x['content_brief'].replace(a,b);assert len(x['content_brief'])<=90
    log.append(dict(sequence=i,before=before,after=dict(x),reason='夹口状态用中性结构描述，或将非情节的编辑排除尾巴改为正面观察目标；通用system保可靠事实门。',independent_review=False))
with (B/'cards.801-900.revised-final-v3.tsv').open('x',encoding='utf8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(r[0]),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(r)
(B/'801-900.final-positive-briefs.actual7.jsonl').open('x',encoding='utf8').write(''.join(C(x)+'\n' for x in log))
