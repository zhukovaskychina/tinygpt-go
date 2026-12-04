import pathlib
B=pathlib.Path(__file__).parent
s=(B.parent/'body-batch-v11/audit_second100.py').read_text(encoding='utf8')
s=s.replace('body-batch-v11/601-700-frozen-v1/cards.actual100.jsonl','body-batch-v11/cards200-registry-v1/registry.actual200.jsonl').replace('1400','1500').replace('701','801')
(B/'audit_first100.py').open('x',encoding='utf8').write(s)
