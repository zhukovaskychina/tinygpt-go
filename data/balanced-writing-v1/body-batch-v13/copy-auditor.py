import pathlib
B=pathlib.Path(__file__).parent
s=(B.parent/'body-batch-v12/audit_second100.py').read_text(encoding='utf8')
s=s.replace('body-batch-v12/801-900-frozen-v1/cards.actual100.jsonl','body-batch-v12/cards200-registry-v1/registry.actual200.jsonl').replace('1600','1700')
s=s.replace("id=f'body-v12-card-","id=f'body-v13-card-").replace('),901)', '),1001)').replace('sequence=901+i','sequence=1001+i')
(B/'audit_first100.py').open('x',encoding='utf8').write(s)
