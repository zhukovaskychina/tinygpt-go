import csv,hashlib,json,pathlib
B=pathlib.Path(__file__).parent;C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
r=list(csv.DictReader((B/'cards.801-900.revised-v1.tsv').open(encoding='utf8'),delimiter='\t'))
u={809:('越来越小的香皂','洗手时我发现香皂比刚拿来时小，问妈妈是不是自己的手长大了。她指着皂上磨圆的边说每次用都会少一点，我搓出泡泡再放回盒里，写一次拿在手里才注意到的变化。','新香皂观察仍与旧物描述近同，改成儿童对大小变化的具体发现与解释。'),837:('晾架上只剩一只红夹子','几只小夹子都夹着衣物，只有一只红夹子挤在晾架末端，我拿近看它的弹簧和张开的两片。家人递来小手帕，我轻按夹尾固定住，回头能从一排衣物间认出这点红。','同夹子基本功能不可凭换材质计独立；增加剩余红夹与补夹手帕的观察事件，仍待正文合组。'),854:('家乡初冬的山坡','初冬家人陪我从家乡村路看山坡，草色浅了，几块石头露在外面，树枝间能见到更远的屋顶。有人背着空筐慢慢走下，写近处路面、坡面与远处村落连起的景色。','修订后水田扶秧、水面天空仍与旧春耕整场景近同，换初冬山坡的空间与季节观察。')}
out=[]
for i,(t,b,why) in u.items():
    x=r[i-801];old=dict(x);x.update(title=t,content_brief=b);assert 40<=len(b)<=90
    out.append(dict(sequence=i,before=old,after=dict(x),reason=why,independent_review=False))
with (B/'cards.801-900.revised-final-v2.tsv').open('x',encoding='utf8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(r[0]),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(r)
(B/'801-900.final-neighbor-revisions.actual3.jsonl').open('x',encoding='utf8').write(''.join(C(x)+'\n' for x in out))
