import contextlib,hashlib,json,os,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime
root=Path(__file__).resolve().parent
assert os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU-only contract: CUDA_VISIBLE_DEVICES must be empty'
assert os.environ.get('OMP_NUM_THREADS')=='1','CPU-only contract: OMP_NUM_THREADS must be 1'
os.chdir(root);sys.path.insert(0,str(root/'scripts'));sys.dont_write_bytecode=True
expected=json.loads((root/'source-sha256.json').read_text())
def hashes():return {p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in expected}
assert hashes()==expected
started=datetime.now().astimezone().isoformat();(root/'test-tmp').mkdir(exist_ok=False);tempfile.tempdir=str(root/'test-tmp')
with (root/'tests.log').open('x') as log,contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
 suite=unittest.TestSuite([unittest.defaultTestLoader.discover(str(root/'scripts'),pattern=name) for name in ['test_train_comprehensive_course.py','test_pack_balanced_course.py','test_course_content_budget.py','test_migrate_course_checkpoint.py','test_balanced_pool_mean.py']])
 result=unittest.TextTestRunner(verbosity=2).run(suite)
 finished=datetime.now().astimezone().isoformat();print('finished_at='+finished)
meta=dict(started_at=started,finished_at=finished,tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),success=result.wasSuccessful(),source_hashes_before=expected,source_hashes_after=hashes(),CUDA_VISIBLE_DEVICES=os.environ['CUDA_VISIBLE_DEVICES'],OMP_NUM_THREADS=os.environ['OMP_NUM_THREADS'],device='cpu',identity='NOT_A_MODEL_EVAL; tiny synthetic numerical checks only; no formal student training')
try:
 import torch
 meta['torch']=torch.__version__
except ImportError:meta['torch']=None
(root/'tests.meta.json').write_text(json.dumps(meta,indent=2)+'\n')
assert hashes()==expected,'code changed during test run'
print(json.dumps({k:v for k,v in meta.items() if not k.startswith('source_hashes')}));sys.exit(0 if result.wasSuccessful() else 1)
