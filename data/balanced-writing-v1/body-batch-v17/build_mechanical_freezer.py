import pathlib
B=pathlib.Path(__file__).parent
s=(B.parent/'body-batch-v16/freeze_mechanical_batch.py').read_text(encoding='utf8')
s=s.replace('body-v16-card-','body-v17-card-').replace('body-v16-plain-','body-v17-plain-').replace('plan_version=16','plan_version=17').replace('range(10,16)','range(10,17)')
s=s.replace("if args.start>1601:oldpaths.append(B/'1601-1700-mechanical-frozen-v1/cards.actual100.jsonl')", "for first in range(1801,args.start,100):oldpaths.append(B/f'{first}-{first+99}-mechanical-frozen-v1/cards.actual100.jsonl')")
with (B/'freeze_mechanical_batch.py').open('x',encoding='utf8') as f:f.write(s)
