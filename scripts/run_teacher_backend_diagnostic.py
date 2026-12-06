"""Sequential isolated inference controls; no student weights or training."""
import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime


def main():
    base = Path(__file__).resolve().parent
    out = base/'teacher-backend-diagnostic-v1'
    out.mkdir(exist_ok=False)
    jobs = base/'backend-diagnostic.jobs.jsonl'
    arms = [('single-penalty105', 1, 1.05), ('batch-penalty105', 6, 1.05), ('batch-penalty100', 6, 1.0)]
    results = []
    for name, batch, penalty in arms:
        print('starting_teacher_control='+name, flush=True)
        command = [sys.executable, '-u', str(base/'teacher_course_worker.py'), '--model', str(base/'teacher-snapshot/model'),
                   '--jobs', str(jobs), '--out', str(out/(name+'.raw.jsonl')), '--batch', str(batch),
                   '--repetition-penalty', str(penalty)]
        with (out/(name+'.log')).open('x') as stream:
            r = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT)
        results.append({'arm': name, 'returncode': r.returncode, 'teacher_only': True})
        if r.returncode:
            break
    (out/'completion.json').write_text(json.dumps({'results': results, 'student_training_performed': False,
                                                  'finished_at': datetime.now().astimezone().isoformat()}, indent=2)+'\n')
    print('finished_at='+datetime.now().astimezone().isoformat(), flush=True)


if __name__ == '__main__':
    main()
