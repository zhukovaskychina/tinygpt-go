"""Frozen full-reader admission check. Never passes --train."""
import json,subprocess,sys
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
report={'started_at':now(),'formal_student_updates':0,'deployment':False,'commands':[],'status':'starting'}
try:
    config=json.loads((ROOT/'training-config.json').read_text())
    command=[sys.executable,'-u',str(ROOT/'scripts/train_source_components.py'),'--manifest',str(ROOT/config['manifest']),'--init',str(ROOT/config['init']),'--persona',str(ROOT/config['persona']),'--out',str(ROOT/'reader-check-final'),'--plan-only']
    for key in ('steps','microbatch','lr','answer-aux-weight','seed','log-every','save-every'):command.extend(['--'+key,str(config[key])])
    subprocess.run(command,check=True);report['commands'].append({'name':'full_actual_trainer_reader','exit_code':0})
    subprocess.run([sys.executable,'-u',str(ROOT/'scripts/run_frozen_experiment.py')],check=True);report['commands'].append({'name':'frozen_input_and_formal_admission_gate','exit_code':0})
    report['status']='passed'
except BaseException as exc:report.update(status='failed',error=str(exc));raise
finally:
    report['finished_at']=now();(ROOT/'reports/final-preflight.json').write_text(json.dumps(report,indent=2)+'\n');print('finished_at='+report['finished_at']+' status='+report['status'],flush=True)
