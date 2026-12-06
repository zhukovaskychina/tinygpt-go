from pathlib import Path
s=Path('out/balanced-course-training-20261203/verify_v13_first100_inputs.py').read_text(encoding='utf-8').replace('1001-1100-frozen-v1','1101-1200-frozen-v1').replace('v13-first100-input','v13-second100-input')
for a,b in [('7a374be9d5fd54dfb9ce6c01ac7c7afd087dfe188d9b60c9cf72351a7a616350','ea1a0ec10f22df88a5e594cf297555a8057145f3d73175af056f77509269aa4f'),('d15b24c6898c14fd5ebbf5a3016d4a3a0886bd30618cfc58b8d48073264e2523','0cffd9ff4d82624a77924aa4d9974add32013236cd64c16c37231f2fa0939daa'),('bececfaa7478e3278f06c0ba7cc0015cdbba9464a14913a222248b238ab222eb','550462505872de94a5bf0236d1eef43387419d5d32ffcabb7aed025955e2946a')]:s=s.replace(a,b)
exec(compile(s,__file__,'exec'))
