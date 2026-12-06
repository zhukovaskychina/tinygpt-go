import pathlib
B=pathlib.Path(__file__).parent
s=(B.parent/'body-batch-v15/audit_first100.py').read_text(encoding='utf8').replace('body-v15-card-','body-v16-card-').replace('1401','1601').replace('2100','2300')
s=s.replace("'body-batch-v14/cards200-registry-v1/registry.actual200.jsonl']","'body-batch-v14/cards200-registry-v1/registry.actual200.jsonl','body-batch-v15/cards200-registry-v1/registry.actual200.jsonl']")
with (B/'audit_first100.py').open('x',encoding='utf8') as f:f.write(s)
