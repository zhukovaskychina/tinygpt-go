import pathlib
B=pathlib.Path(__file__).parent
s=(B/'audit_first100.py').read_text(encoding='utf8')
s=s.replace("'body-batch-v12/cards200-registry-v1/registry.actual200.jsonl'","'body-batch-v12/cards200-registry-v1/registry.actual200.jsonl','body-batch-v13/1001-1100-frozen-v1/cards.actual100.jsonl'").replace('1700','1800')
s=s.replace('),1001)', '),1101)').replace('sequence=1001+i','sequence=1101+i')
(B/'audit_second100.py').open('x',encoding='utf8').write(s)
