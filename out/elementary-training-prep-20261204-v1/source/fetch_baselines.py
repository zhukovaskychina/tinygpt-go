import json
from gpu_io import ROOT,REMOTE,PY,connect,run,get
c=connect()
try:
    for rel in ['baseline-content-receipts.jsonl','baseline-content-receipts.jsonl.meta.json','reports/baseline-content-teacher.log','baseline-answer-ce-groups/summary.json','baseline-answer-ce-groups/answer-ce.raw.jsonl','baseline-answer-ce-groups/groups.raw.jsonl','reader-check-v1/frozen.json','reports/reader-check-v1.log']:
        get(c,rel)
    stdout,stderr,code=run(c,[PY,'-m','unittest','discover','-s',REMOTE+'/scripts','-p','test_balanced_pool_mean.py','-v'],check=False)
    (ROOT/'reports/balanced-pool-mean-tests.log').write_text(stdout+stderr,encoding='utf-8')
    if code:raise RuntimeError('balanced pool tests failed')
    print(stdout[-1000:]+stderr[-1000:])
finally:c.close()
