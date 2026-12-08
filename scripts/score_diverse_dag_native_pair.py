"""Score one signed checkpoint on the two fixed, matched open views, serially on four CPU threads."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

VIEWS=(('original','ebe2db2fc51b23a65d4b101fe8d30c571a4be33c10aa68d6286b9a7470bcda0e',
        '50adbcac83175f70c689a410db59801b810bf333a5e3dd721dd6ff7022d9e102'),
       ('screened','724e90ab1b78f6cc3abe59fe2531b15f1b8f7fe36361672891b99fc8deb16ab0',
        '2dea1c192417492e482ede5747b7ee341413b38faf006ee447cf9ea92b05acfd'))


def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def check(test,why):
    if not test:raise ValueError(why)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for n in ('original','screened','model','sidecar','out'):parser.add_argument('--'+n,required=True,type=Path)
    parser.add_argument('--expected-model',required=True);parser.add_argument('--expected-sidecar',required=True)
    parser.add_argument('--step',required=True,type=int);a=parser.parse_args()
    check(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.getpriority(os.PRIO_PROCESS,0)==12,'requires CPU-only, nice12')
    check(sha(a.model)==a.expected_model and sha(a.sidecar)==a.expected_sidecar,'unregistered model or sidecar')
    meta=json.loads(a.sidecar.read_bytes())
    check(meta['steps_done']==a.step and meta['checkpoint_sha256']==a.expected_model and meta['deployment'] is False,'unexpected checkpoint identity')
    packs={'original':a.original,'screened':a.screened}
    for view,packet,case in VIEWS:
        root=packs[view]
        check(sha(root/'packet.tar.xz')==packet and sha(root/'dev.jsonl')==case and
              sha(root/'score_diverse_dag_cpu.py')=='7eaf19cabb9a0141ecbe36123b461c8070751bd3c8330ea3718d31e971a149f5',
              'incorrect frozen native panel')
    a.out.mkdir(exist_ok=False)
    started=datetime.now().astimezone().isoformat(timespec='seconds')
    results={}
    for view,_,case in VIEWS:
        root=packs[view]
        print('begin',view,case,flush=True)
        subprocess.run([sys.executable,'-u',str(root/'score_diverse_dag_cpu.py'),'--pack',str(root),'--model',str(a.model),
           '--expected-model-sha',a.expected_model,'--out',str(a.out/view),'--threads','4'],check=True)
        results[view]={'raw_sha256':sha(a.out/view/'raw.jsonl'),'summary_sha256':sha(a.out/view/'summary.json')}
    p=a.out/'paired-run.json';record=dict(started_at=started,finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),
          model_sha256=a.expected_model,sidecar_sha256=a.expected_sidecar,steps_done=a.step,results=results,runner_sha256=sha(Path(__file__)))
    with p.open('x',encoding='utf8') as f:json.dump(record,f,indent=2);f.write('\n')
    print('finished_at='+record['finished_at'],flush=True)


if __name__=='__main__':main()
