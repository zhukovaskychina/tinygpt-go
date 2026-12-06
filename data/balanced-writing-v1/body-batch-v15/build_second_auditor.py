import pathlib
B=pathlib.Path(__file__).parent
s=(B/'audit_first100.py').read_text(encoding='utf8').replace('1401','1501').replace('2100','2200')
s=s.replace("'body-batch-v14/cards200-registry-v1/registry.actual200.jsonl']","'body-batch-v14/cards200-registry-v1/registry.actual200.jsonl','body-batch-v15/1401-1500-frozen-v1/cards.actual100.jsonl']")
with (B/'audit_second100.py').open('x',encoding='utf8') as f:f.write(s)
