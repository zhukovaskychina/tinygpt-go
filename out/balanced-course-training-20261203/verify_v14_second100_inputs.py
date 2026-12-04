from pathlib import Path
s=Path('out/balanced-course-training-20261203/verify_v13_first100_inputs.py').read_text(encoding='utf-8').replace('body-batch-v13/1001-1100-frozen-v1','body-batch-v14/1301-1400-frozen-v1').replace('v13-first100-input','v14-second100-input')
for a,b in [('7a374be9d5fd54dfb9ce6c01ac7c7afd087dfe188d9b60c9cf72351a7a616350','48210d54555cc1d8974bf5a3d3c12a37fca77f82308ae8511143010e2043bac1'),('d15b24c6898c14fd5ebbf5a3016d4a3a0886bd30618cfc58b8d48073264e2523','ffe8d1af2d71a8de7eef64d76c022a784d8d0e4cb100c598ae13c42e80e19ed6'),('bececfaa7478e3278f06c0ba7cc0015cdbba9464a14913a222248b238ab222eb','ed07260281793975cccb4b2958fd9b9467f836c964a1437061f71648714a28c3')]:s=s.replace(a,b)
exec(compile(s,__file__,'exec'))
