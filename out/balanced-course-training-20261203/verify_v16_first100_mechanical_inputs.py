from pathlib import Path
s=Path('out/balanced-course-training-20261203/verify_v13_first100_inputs.py').read_text(encoding='utf-8').replace('body-batch-v13/1001-1100-frozen-v1','body-batch-v16/1601-1700-mechanical-frozen-v1').replace('v13-first100-input','v16-first100-mechanical-input')
for a,b in [('7a374be9d5fd54dfb9ce6c01ac7c7afd087dfe188d9b60c9cf72351a7a616350','f7164853eea07814701ad2d750c8706a9be620016266cfd88bf1ea1a4fc533e7'),('d15b24c6898c14fd5ebbf5a3016d4a3a0886bd30618cfc58b8d48073264e2523','4f1008e7241b2b804572a28ba5acc1f51ad7da1d308f53f32193fe5c6e51cb25'),('bececfaa7478e3278f06c0ba7cc0015cdbba9464a14913a222248b238ab222eb','96076ff1d5e766493ddf39bed83249ab672ecf88f08d496ab37eb7c99aab532a')]:s=s.replace(a,b)
exec(compile(s,__file__,'exec'))
