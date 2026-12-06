import pathlib
B=pathlib.Path(__file__).parent
s=(B.parent/'body-batch-v13/audit_first100.py').read_text(encoding='utf8')
s=s.replace("'body-batch-v12/cards200-registry-v1/registry.actual200.jsonl'","'body-batch-v12/cards200-registry-v1/registry.actual200.jsonl','body-batch-v13/cards200-registry-v1/registry.actual200.jsonl'").replace('1700','1900')
s=s.replace("id=f'body-v13-card-","id=f'body-v14-card-").replace('),1001)', '),1201)').replace('sequence=1001+i','sequence=1201+i')
(B/'audit_first100.py').open('x',encoding='utf8').write(s)
