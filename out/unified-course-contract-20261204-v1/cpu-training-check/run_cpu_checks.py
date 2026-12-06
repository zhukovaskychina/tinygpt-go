from pathlib import Path
import sys,unittest,json,hashlib
from datetime import datetime
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'scripts'))
suite=unittest.TestSuite()
for name in ['test_course_row_contract','test_train_comprehensive_course','test_balanced_pool_mean']:
 suite.addTests(unittest.defaultTestLoader.loadTestsFromName(name))
result=unittest.TextTestRunner(verbosity=2).run(suite)
report={'finished_at':datetime.now().astimezone().isoformat(timespec='seconds'),'tests':result.testsRun,'skipped':len(result.skipped),'failures':len(result.failures),'errors':len(result.errors),'passed':result.wasSuccessful(),'device':'cpu','not_student_training':True}
(root/'report.json').write_text(json.dumps(report,indent=2)+'\n')
print('finished_at='+report['finished_at'],flush=True)
print(json.dumps(report),flush=True)
raise SystemExit(0 if result.wasSuccessful() and not result.skipped else 1)
