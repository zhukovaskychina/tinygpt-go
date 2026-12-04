"""Frozen 8K experiment entry. --train is explicit and logs are persistent."""
import argparse,json,os,sys
from pathlib import Path
from datetime import datetime
from course_row_contract import sha
ROOT=Path(__file__).resolve().parents[1];OLD=ROOT.parent/'elementary-training-prep-20261204-v1'
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--train',action='store_true');args=ap.parse_args();print('preflight_started_at='+datetime.now().astimezone().isoformat(),flush=True)
    f=json.loads((ROOT/'frozen-inputs.json').read_text());c=json.loads((ROOT/'training-config.json').read_text())
    for relative,digest in f['files'].items():
        p=(ROOT/relative).resolve()
        if not (p.is_relative_to(ROOT.resolve()) or p.is_relative_to(OLD.resolve())) or sha(p)!=digest:raise ValueError('frozen input changed: '+relative)
    print('frozen_8k_preflight=passed files='+str(len(f['files'])),flush=True)
    if not args.train:return
    command=[sys.executable,'-u',str(ROOT/'scripts/train_context8k.py'),'--manifest',str(ROOT/c['manifest']),'--init',str(ROOT/c['init']),'--persona',str(ROOT/'reference/persona.json'),'--out',str(ROOT/c['output'])]
    for k in ('steps','microbatch','max-microbatch-attention','lr','answer-aux-weight','seed','log-every','save-every'):command.extend(['--'+k,str(c[k])])
    os.execv(sys.executable,command)
if __name__=='__main__':main()
