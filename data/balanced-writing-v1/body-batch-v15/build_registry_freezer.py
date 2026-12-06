import pathlib
B=pathlib.Path(__file__).parent
s=(B.parent/'body-batch-v14/freeze_registry200.py').read_text(encoding='utf8').replace('1201-1300','1401-1500').replace('1301-1400','1501-1600')
with (B/'freeze_registry200.py').open('x',encoding='utf8') as f:f.write(s)
