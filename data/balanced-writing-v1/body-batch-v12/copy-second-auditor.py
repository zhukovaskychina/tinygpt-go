import pathlib
B=pathlib.Path(__file__).parent
s=(B/'audit_first100-v2.py').read_text(encoding='utf8')
s=s.replace("'body-batch-v11/cards200-registry-v1/registry.actual200.jsonl'","'body-batch-v11/cards200-registry-v1/registry.actual200.jsonl','body-batch-v12/801-900-frozen-v1/cards.actual100.jsonl'")
s=s.replace('1500','1600').replace('801','901')
# The added frozen directory must stay801-900; range replacement is only for new IDs.
s=s.replace('body-batch-v12/901-900-frozen-v1','body-batch-v12/801-900-frozen-v1')
(B/'audit_second100.py').open('x',encoding='utf8').write(s)
