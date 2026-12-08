"""Check the three native baselines on the exact same 648 public dialogs and aggregate raw predictions."""
from collections import Counter
from pathlib import Path
import json

from audit_visit_rename_stream import s0,save
from audit_triad_visit_rename import records,must
from prepare_diverse_dag_twohop import DEST
from score_diverse_dag_cpu import summarize

OUT=s0.OUT/'diverse-dag-open-before-training-cpu-20261202-v1'


def verify():
    mf=s0.read(DEST/'manifest.json');p=DEST/'dev.jsonl';src=list(records(p))
    regs={r['scene']:r for r in s0.read(DEST/'families.json') if r['split']=='dev'}
    must(len(regs)==54 and len(src)==648 and s0.sha(p)==mf['files']['dev.jsonl'],'wrong public panel')
    neighborhood=s0.OUT/'diverse-dag-inventory-20261202-v1/local-overlap.json'
    must(s0.sha(neighborhood)=='8640aa044feea93d3ec3f74444ca05edb573180b3ca0f2c869d559cb62e25dbc','changed local family membership')
    seen=set(s0.read(neighborhood)['dev_family_ids_with_neighborhood_seen'])
    res={};order=s0.read(OUT/'models.json');last=''
    for tag,(_,model) in order.items():
        root=OUT/tag;inp=s0.read(root/'inputs.json');scores=s0.read(root/'summary.json');rows=list(records(root/'raw.jsonl'))
        must(inp['source_sha256']==s0.sha(p) and inp['model_sha256']==model and inp['CUDA_VISIBLE_DEVICES']=='' and
             inp['device']=='cpu' and inp['nice']==12 and inp['threads']==4 and inp['greedy_tokens']==32 and inp['batch']==12,'wrong CPU protocol')
        must(s0.sha(root/'raw.jsonl')==scores['raw_sha256'] and scores['started_at']>=last,'changed raw or overlapping models')
        last=scores['finished_at'];actual=Counter()
        for r,q in zip(rows,src,strict=True):
            must(all(r[k]==q[k] for k in ('id','question','answer','representation','world','cell','layout','scene')),'different prompt/target')
            must(r['gold_ids'][-2:]==[2,1] and r['correct']==(r['output_ids']==r['gold_ids'][:-2] and r['finish_reason'] in ('eos','newline')),
                 'incorrect native exact match')
            must(r['weak_family']==regs[r['scene']]['weak_unrooted_family'] and r['family']==regs[r['scene']]['family'],'family differs')
            actual[r['answer']]+=1
        must(actual==dict.fromkeys(('是','否','无法确定'),216) and summarize(rows)==scores['panels'],'unbalanced or unreproducible score')
        panels=scores['panels'];families={k:v for k,v in panels.items() if k.startswith('family/')}
        must(len(families)==18 and all(v['scenes']==3 for v in families.values()),'family support differs')
        local={label:summarize([r for r in rows if (r['family'] in seen)==found])['all'] for label,found in (('seen',True),('new',False))}
        must(all(v['scenes']==27 for v in local.values()),'local structural denominators differ')
        res[tag]={'model_sha256':model,'raw_sha256':scores['raw_sha256'],'summary_sha256':s0.sha(root/'summary.json'),
                  'started_at':scores['started_at'],'finished_at':scores['finished_at'],'panels':panels,'local_structure':local}
    receipt={'schema':'diverse-dag-648-native-baseline-verification-v1','deployment':False,'dev_sha256':s0.sha(p),
             'dataset_manifest_sha256':s0.sha(DEST/'manifest.json'),'native_package_sha256':s0.sha(OUT/'packet.tar.xz'),
             'rowwise_input_output_checks':648*len(res),'local_neighborhood_registry_sha256':s0.sha(neighborhood),
             'models':res,'verifier_sha256':s0.sha(Path(__file__))}
    target=OUT/'verified-native-results.json';save(target,receipt)
    print(s0.sha(target),flush=True)


if __name__=='__main__':verify()
