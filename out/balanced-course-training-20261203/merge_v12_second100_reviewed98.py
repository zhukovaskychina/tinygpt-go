from pathlib import Path
s=Path('out/balanced-course-training-20261203/merge_v12_first100_reviewed92.py').read_text(encoding='utf-8')
for a,b in [
 ('801-900','901-1000'),('801-850','901-950'),('851-900','951-1000'),('editor26','editor17'),('actual26','actual17'),('comp29','comp27'),('actual29','actual27'),('root-followup4','root-followup6'),('actual4','actual6'),
 ('039f763fc6f9729d58049a1f045d7ec58120fc0d68a4ab5598467d8903c8e718','ea9628403eb8cc25b4fb3cad428f18623cf3fd5f0a90c808263f19c0454da069'),
 ('33070fdeba4ce428ac7199d5af2a4eadd5b5450435cb7d833f2523f7c782cb64','e814b180569773626e2b137f5043cb4acc3d3b8dc6281af5a2435887402c2a1d'),
 ('21c5c1a4017b8f4a1386619638c906a140dab3a9c98e8bbd2e1e5653fb093e9e','3faea63f1fd510c4de3129d9e32fc55fa2fc7e9ef9058e9b397e95ef0490233f'),
 ('124a700f0bc3085804156670ed5484b588817c230f3dcd5bf065a56fb0a0cb68','7ca4cff5079acdec2d972f101b609c80600c9dd7847171bb8d49376fe1dae7b9'),
 ('72299b210846a562f56ed9d5cd8b703580f9187df29391e695f4274d2e26f7cb','e0400ecae0c3d060318312f15b8857b86b66eb58bfcd65236bb4d73236b4fad4'),
 ('b7c1e35ea227bcbab44d9c497cc38ed0830b8f0ec51b45d1a211fbf00ac7c61b','37195b15bff9b4401342885efa4967f1cd5991c1179a623f3faacb4a47c88760'),
 ("r['decision']=='accept' and r['independent_new_change_review_pass'] and r['effective_body_review_pass_with_precise_inherited_base']","r['decision']=='accept_root_followup' and r['independent_new_root_change_pass'] and r['effective_body_and_pair_review_pass_with_precise_base']"),
 ('x[\'sequence\']-800','x[\'sequence\']-900'),('holds={842,846,847,854,878,881,893,897}','holds={940,956}'),('len(out)==92','len(out)==98'),('})==92','})==98'),('values())==38','values())==54'),('reviewed92','reviewed98'),('pairs.actual92','pairs.actual98'),('rows=92,parents=92,original_teacher_bodies=38,edited_bodies=54,question_changes=2','rows=98,parents=98,original_teacher_bodies=54,edited_bodies=44,question_changes=0')]:s=s.replace(a,b)
start=s.index("assert {k for k,x in out.items() if x['question']!=A[k]['question']}")
end=s.index('ns=json.loads',start)
s=s[:start]+"assert all(x['question']==A[k]['question'] for k,x in out.items())\n"+s[end:]
exec(compile(s,__file__,'exec'))
