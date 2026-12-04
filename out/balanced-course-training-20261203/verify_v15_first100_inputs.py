from pathlib import Path
s=Path('out/balanced-course-training-20261203/verify_v13_first100_inputs.py').read_text(encoding='utf-8').replace('body-batch-v13/1001-1100-frozen-v1','body-batch-v15/1401-1500-frozen-v1').replace('v13-first100-input','v15-first100-input')
for a,b in [('7a374be9d5fd54dfb9ce6c01ac7c7afd087dfe188d9b60c9cf72351a7a616350','f05d4185ffa2e6331543a89caef0c1674238d460ddfed161205e5850d824f3a4'),('d15b24c6898c14fd5ebbf5a3016d4a3a0886bd30618cfc58b8d48073264e2523','dcd7c1de13c3c407b7173276bd08b9f7a50321d5dd6f9db756ca0b969b39c7d6'),('bececfaa7478e3278f06c0ba7cc0015cdbba9464a14913a222248b238ab222eb','880163902a785c2ec2260f1b76e2c13b7921cafa502de398cc45677885ccb845')]:s=s.replace(a,b)
exec(compile(s,__file__,'exec'))
