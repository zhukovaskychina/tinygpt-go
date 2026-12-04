from pathlib import Path
s=Path('out/balanced-course-training-20261203/verify_v13_first100_inputs.py').read_text(encoding='utf-8').replace('body-batch-v13/1001-1100-frozen-v1','body-batch-v14/1201-1300-frozen-v1').replace('v13-first100-input','v14-first100-input')
for a,b in [('7a374be9d5fd54dfb9ce6c01ac7c7afd087dfe188d9b60c9cf72351a7a616350','1684fbd19bbb79d9fb9f2ada4d33c382ccd09ecb0d0c8d4d1334cd4ce348978c'),('d15b24c6898c14fd5ebbf5a3016d4a3a0886bd30618cfc58b8d48073264e2523','0ac0b7fde07cd1eaf5f41bd652853a59fbce04a1bd8e450936133fcc3832574e'),('bececfaa7478e3278f06c0ba7cc0015cdbba9464a14913a222248b238ab222eb','ac0a49f70ab2841dff9e9e0d0f2c8d98c08f5c718d47141cf6a4e23dd5c92e17')]:s=s.replace(a,b)
exec(compile(s,__file__,'exec'))
