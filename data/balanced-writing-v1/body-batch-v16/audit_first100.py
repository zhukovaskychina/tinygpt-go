"""Read-only TF-IDF retrieval; author must actually read retrieved full briefs."""
import collections, csv, hashlib, json, math, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[3]
BASE=pathlib.Path(__file__).parent
CAN=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
SHA=lambda x:hashlib.sha256(x.encode('utf8') if isinstance(x,str) else x).hexdigest()
OLD_PATHS=[ROOT/'data/balanced-writing-v1'/p for p in ['body-batch-v5/frozen/cards.frozen.jsonl','body-batch-v7/cards.actual200.jsonl','body-batch-v8/cards.actual200.jsonl','body-batch-v9/cards400-registry-v1/registry.actual400.jsonl','body-batch-v10/cards200-registry-v1/registry.actual200.jsonl','body-batch-v11/cards200-registry-v1/registry.actual200.jsonl','body-batch-v12/cards200-registry-v1/registry.actual200.jsonl','body-batch-v13/cards200-registry-v1/registry.actual200.jsonl','body-batch-v14/cards200-registry-v1/registry.actual200.jsonl','body-batch-v15/cards200-registry-v1/registry.actual200.jsonl']]

def audit(source):
    old=[]
    for p in OLD_PATHS:
        for x in map(json.loads,p.read_text(encoding='utf8').splitlines()):
            old.append(dict(source_file=str(p.relative_to(ROOT)).replace('\\','/'),source_file_sha256=SHA(p.read_bytes()),id=x.get('id',x.get('source_card_id')),title=x['title'],content_brief=x.get('brief',x.get('content_brief')),row_sha256=SHA(CAN(x))))
    new=[dict(x,id=f'body-v16-card-{i:04d}') for i,x in enumerate(csv.DictReader(source.open(encoding='utf8'),delimiter='\t'),1601)]
    assert len(old)==2300 and len(new)==100
    allr=old+new;vectors=[collections.Counter(s[i:i+2] for i in range(len(s)-1) if not any(c in '，。；、：？！《》“”' for c in s[i:i+2])) for x in allr for s in [x['title']+x['content_brief']]]
    df=collections.Counter(g for v in vectors for g in v);vs=[{g:n*(math.log((len(allr)+1)/(df[g]+1))+1) for g,n in v.items()} for v in vectors];norm=[math.sqrt(sum(n*n for n in v.values())) for v in vs]
    def sim(i,j):return sum(n*vs[j].get(g,0) for g,n in vs[i].items())/(norm[i]*norm[j])
    return [dict(sequence=1601+i,card=x,nearest_cards=[dict(allr[j],score=round(v,6),pool='old2300' if j<len(old) else 'current100') for v,j in sorted(((sim(len(old)+i,j),j) for j in range(len(allr)) if j!=len(old)+i),reverse=True)[:3]],index_old_count=len(old),author_read_top2_full_briefs=False,metric_is_semantic_proof=False) for i,x in enumerate(new)]

if __name__=='__main__':
    source=BASE/sys.argv[1];out=BASE/sys.argv[2]
    with out.open('x',encoding='utf8',newline='\n') as f:f.write(''.join(CAN(x)+'\n' for x in audit(source)))
    print(SHA(out.read_bytes()))
