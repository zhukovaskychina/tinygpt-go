import pathlib
B=pathlib.Path(__file__).parent
s=(B/'audit_first100.py').read_text(encoding='utf8').replace("'body-batch-v13/cards200-registry-v1/registry.actual200.jsonl']","'body-batch-v13/cards200-registry-v1/registry.actual200.jsonl','body-batch-v14/1201-1300-frozen-v1/cards.actual100.jsonl']")
s=s.replace('1201','1301').replace('1900','2000')
with (B/'audit_second100.py').open('x',encoding='utf8') as f:f.write(s)
