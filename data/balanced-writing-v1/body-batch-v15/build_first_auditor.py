import pathlib
B=pathlib.Path(__file__).parent
s=(B.parent/'body-batch-v14/audit_first100.py').read_text(encoding='utf8')
s=s.replace("'body-batch-v13/cards200-registry-v1/registry.actual200.jsonl']","'body-batch-v13/cards200-registry-v1/registry.actual200.jsonl','body-batch-v14/cards200-registry-v1/registry.actual200.jsonl']")
s=s.replace('body-v14-card-','body-v15-card-').replace('1201','1401').replace('1900','2100')
with (B/'audit_first100.py').open('x',encoding='utf8') as f:f.write(s)
