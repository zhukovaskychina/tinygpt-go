from pathlib import Path
p=Path('out/balanced-course-training-20261203/submit_resident_teacher_v5.py');s=p.read_text(encoding='utf-8')
changes=[("p.add_argument('--jobs',required=True)","p.add_argument('--trajectories',required=True)"),('Path(a.jobs)','Path(a.trajectories)'),("'jobs.jsonl'","'trajectories.jsonl'"),("P['id']+'.raw.jsonl'","P['id']"),("mode='single'","mode='stepwise'"),("batch=12,seed=20261204,repetition_penalty=1.05,enable_thinking=False","batch=8,seed=20261204,enable_thinking=False")]
for a,b in changes:
 assert a in s,a;s=s.replace(a,b)
compile(s,'derived-stepwise-submitter','exec')
q=p.with_name('submit_resident_stepwise_v5.py');q.open('x',encoding='utf-8').write(s);print(q)
