"""Strict, explicitly activation-bound scoring of the same-size ReLU/GELU control."""
import argparse
import json
from pathlib import Path
import score_cohort_balance as base

HELPER='03d44c6e9944b99432533d3468ed493d86da6f17a0b83e503bf6fc3c09caa32f'
KERNEL='945dbe41efa64b5f63964b407c0fdf61da2ede29e5f12260f3e6b672317671cd'

def validate_activation(report_config,record,activation):
    if activation not in ('relu','gelu'):raise ValueError('explicit relu or gelu required')
    model_config=record.get('config',{})
    expected=dict(vocab_size=649,context=4096,dim=64,heads=4,layers=3,fused=True)
    allowed=set(expected)|{'alibi','gelu'}
    for config in (report_config,model_config):
        if not isinstance(config,dict) or set(config)-allowed or any(config.get(k)!=v for k,v in expected.items()):
            raise ValueError('unexpected controlled architecture')
        if config.get('fused') is not True or any(type(config.get(k)) is not int for k in expected if k!='fused'):
            raise ValueError('controlled config types differ')
        if config.get('alibi',False) is not False or config.get('gelu',False) is not (activation=='gelu'):
            raise ValueError('actual model/report activation mismatch')
    if record.get('byte_fallback',False) is not False:raise ValueError('controlled tokenizer must remain fixed649')
    versions=(4,) if activation=='gelu' else (1,)
    if type(record.get('version')) is not int or record.get('version') not in versions:raise ValueError('activation/version mismatch')

def main():
    p=argparse.ArgumentParser()
    for key in ('manifest','cases','report','out'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--task',choices=('size',),required=True)
    p.add_argument('--activation',choices=('relu','gelu'),required=True);a=p.parse_args()
    if a.out.exists():raise ValueError('preserve previous score')
    if base.digest(Path(base.__file__))!=HELPER or base.digest(Path(base.kernel.__file__))!=KERNEL:
        raise ValueError('frozen binding/scoring dependencies changed')
    raw=json.loads(a.report.read_text(encoding='utf-8-sig'))
    rows,entry,_=base.bind_source(a.cases,a.manifest,raw,a.task)
    model_path=Path(raw['model'])
    if raw.get('random_baseline') is not False or raw['sha256'].get(raw['model'])!=base.digest(model_path):
        raise ValueError('actual model/mode mismatch')
    record=json.loads(model_path.read_text(encoding='utf-8-sig'))
    validate_activation(raw.get('config',{}),record,a.activation)
    score=base.summarize(rows,raw)
    score.update(task=a.task,activation=a.activation,split=entry['split'],auxiliary=entry['auxiliary'],
        expected_rows=entry['rows'],model=raw['model'],model_sha256=base.digest(model_path),
        cases=str(a.cases),cases_sha256=base.digest(a.cases),manifest_sha256=base.MANIFEST,
        predictions=str(a.report),predictions_sha256=base.digest(a.report),
        script_sha256=base.digest(Path(__file__)),binding_helper_sha256=HELPER,kernel_sha256=KERNEL,
        scope='fixed same-weight activation control, public internal single-fact development; no general/blind claim')
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(score,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(score,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
