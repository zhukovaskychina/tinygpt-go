"""Frozen post-training raw evaluations; no automatic semantic release gate."""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--model',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);args=ap.parse_args();args.out.mkdir(parents=True)
    commands=[
      [sys.executable,'-u',str(ROOT/'scripts/eval_units_contract.py'),'--model',str(args.model),'--tools',str(ROOT/'reference/eval-tools'),'--reference-evaluator',str(ROOT/'reference/eval_six_abilities.py'),'--persona',str(ROOT/'reference/persona.json'),'--six-dir',str(ROOT/'evaluation/retention'),'--out',str(args.out/'six'),'--batch-size','32','--task-labels','strip'],
      [sys.executable,'-u',str(ROOT/'scripts/eval_tools_inputschema.py'),'--model',str(args.model),'--data',str(ROOT/'evaluation/tools.closedloop.opened100.jsonl'),'--persona',str(ROOT/'reference/persona.json'),'--out',str(args.out/'tools'),'--tools-dir',str(ROOT/'tools'),'--device','cuda','--limit','100','--tokens','192'],
      [sys.executable,'-u',str(ROOT/'scripts/eval_answer_ce_groups.py'),'--model',str(args.model),'--out',str(args.out/'answer-ce-groups')],
      [sys.executable,'-u',str(ROOT/'scripts/score_baseline_oracles.py'),'--raw',str(args.out/'six/raw.jsonl'),'--out',str(args.out/'oracles')]]
    for i,command in enumerate(commands):
        with (args.out/f'eval-{i}.log').open('x',encoding='utf-8') as stream:subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT,check=True)
    (args.out/'review-required.json').write_text(json.dumps({'deployment':False,'automatic_delivery':False,'policy':'Review new actual chat/essay/cot outputs and added reasoning explanations under the same frozen rubric. All six final scores need 100 scorable cases; >5 percentage-point loss against baseline is regression. Review tool alternate final wording/plans separately; do not treat exact-reference failures as semantic failures. Never reuse baseline annotations for different output hashes. Invalid teacher receipts are measurement failures, never student zeros.','baseline':str(ROOT/'baseline-final-v2/report.json')},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
