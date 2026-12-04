from pathlib import Path
s=Path('out/balanced-course-training-20261203/verify_v13_first100_inputs.py').read_text(encoding='utf-8').replace('body-batch-v13/1001-1100-frozen-v1','body-batch-v15/1501-1600-frozen-v1').replace('v13-first100-input','v15-second100-input')
for a,b in [('7a374be9d5fd54dfb9ce6c01ac7c7afd087dfe188d9b60c9cf72351a7a616350','04a4855f3646ad13edd9383550da1a7dfcdf2c2ccb4ec469ca3b7027359372a8'),('d15b24c6898c14fd5ebbf5a3016d4a3a0886bd30618cfc58b8d48073264e2523','480a8d7c4ac224e908c5329a2991172489ccb991a79b9031feea1ecce0304206'),('bececfaa7478e3278f06c0ba7cc0015cdbba9464a14913a222248b238ab222eb','f2e994d19abdbfc4425c090c9e7616414abe37f2a8855ed0d703a8cea29a4a2f')]:s=s.replace(a,b)
exec(compile(s,__file__,'exec'))
