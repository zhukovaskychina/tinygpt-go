"""CPU-only compatibility check of the frozen cross-structure inputs with the real training components."""
from collections import Counter
import json
import os
from pathlib import Path
import sys

from audit_visit_rename_stream import s0,save
from prepare_diverse_dag_visit_course import OUT,CONTROL
from diverse_dag_training_input import TrainingInput,check
from check_diverse_dag_replay_exposure import RELEASE


def main():
    os.environ['CUDA_VISIBLE_DEVICES']=''
    prem=s0.OUT/'per-visit-premise-first-ce-engine-20261202-v1/engine'
    v=s0.OUT/'per-visit-renamed-triad-engine-20261202-v1/engine'
    small=s0.OUT/'anchored-S-plus-small-graph-144-engine-20261202-v1/engine'
    here=Path(__file__).resolve().parent
    tools=s0.ROOT/'tools'
    sys.path[:0]=list(map(str,(prem,v,small,s0.G,s0.OUT/'twohop-whole-scene-h-20261202-v2/engine',tools)))
    import torch,torch_gpt as tg,torch_train as tt
    import train_h_scene as h,g_role_trainer as g,visit_premise_loss as aux,train_anchored_graph as study
    from visit_triad_course import VisitIndex
    check(not torch.cuda.is_available(),'unexpected CUDA');torch.set_num_threads(2);torch.set_num_interop_threads(1)
    src=TrainingInput(OUT,RELEASE)
    m=src.manifest
    cfg_weights=s0.OUT/'reasoning-expansion/clean-goal-20261201/weights'
    parents={'student':cfg_weights/'mixed-2026-12-02-025654-anchored-role-repair-1024.json',
        'parent':cfg_weights/'mixed-2026-12-02-021752-expanded-name-role-2k.json',
        'chat':cfg_weights/'mixed-2026-12-02-002857-binding-replay-foundation-10k.json',
        'tools':s0.OUT/'elementary-20m/run1-full.json'}
    check({n:s0.sha(p) for n,p in parents.items()}=={'student':m['parent']['checkpoint_sha256'],**m['teacher_sha256']},'wrong base models')
    try:VisitIndex(OUT,s0.DATA/'small-query-triad-v1')
    except KeyError as err:
        rejected=str(err)
        check(rejected.startswith("'dag-train-"),'old loader failed for unrelated reason')
    else:raise AssertionError('legacy 360-scene sampler unexpectedly accepted a different curriculum')
    cfg,vocab,w=tg.read_checkpoint(parents['student']);model=tg.GPT(cfg).eval();model.load_flat(w);del w
    pp=s0.OUT/'small-query-triad-scorer-20261202-v1/persona.json'
    check(s0.sha(pp)=='8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888','wrong persona')
    enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**s0.read(pp))
    native=g.Corpus(OUT/'train.jsonl',enc,prefix,tt.encode_row,cfg['context'])
    check(len(native)==144000, 'wrong main corpus')
    targets=h.positions(native,({'rows':range(i,i+6)} for i in range(0,len(native),6)),enc,tg.EOS)
    check(Counter(v[2] for v in targets.values())==dict.fromkeys(('是','否','无法确定'),48000),'native first targets differ')
    side=aux.Course(OUT/'premises',OUT/'train.jsonl')
    readouts=[]
    def encode(q):return aux.encode_decision(q,enc,prefix,tt.encode_row,cfg['context'],tg.EOS)
    aux_lens=Counter()
    with (OUT/'premises/train.jsonl').open('rb') as f:
        for b in f:
            pos,label=encode(json.loads(b));aux_lens[len(pos)]+=1
    check(sum(aux_lens.values())==24000,'incomplete optional targets')
    old_routes=Counter()
    for step in range(1,6001):
        rows,scenes,extra=src.draw(step)
        check(len(rows)==144 and len(extra)==4 and len(scenes)==2,'invalid update')
        old_routes.update(q[2] or 'none' for q in rows[:120])
    with torch.inference_mode():
        for step in (1,6000):
            rows,visits,ex=src.draw(step);ids=[i for _,i,_ in rows[120:]]
            samples=[(native,i) for i in ids]
            loss=sum(float(study.graph_loss(torch,g,model,mb,'cpu',tg.EOS,targets)) for mb in g.microbatches(samples,9000,10000000))
            side_ce,actual=aux.side_loss(torch,model,side,step,ids,encode,'cpu')
            check(0<loss<100 and 0<float(side_ce)<100 and actual==list(ex),'S1024 loss or selected premise index differs')
            preds=[]
            for q in side.rows(step):
                x,gold=encode(q);logit=model(torch.tensor([x]))[0,-1].float()
                preds.append(float(logit.logsumexp(0)-logit[gold]))
            check(abs(sum(preds)/4-float(side_ce))<1e-4,'packed vs individually computed full-vocabulary CE drift')
            readouts.append(dict(step=step,scenes=[r['visit_scene'] for r in visits],graph_ids=ids,graph_loss_24_over_144_plus_first_quarter=loss,
                first_ce_4_over_4=float(side_ce),separate_full_softmax_ce=preds,auxiliary_indices=actual))
    p=RELEASE/'real-component-preflight.json'
    save(p,dict(training_started=False,optimizer_steps=0,cuda_visible=False,threads=2,interop=1,torch_version=str(torch.__version__),
        model_sha256=m['parent']['checkpoint_sha256'],teacher_sha256=m['teacher_sha256'],persona_sha256=s0.sha(pp),
        module_sha256={x.__name__:s0.sha(Path(x.__file__)) for x in (tt,tg,g,h,aux,study)},
        training_input_module_sha256=s0.sha(here/'diverse_dag_training_input.py'),native_rows=len(native),
        native_context=cfg['context'],native_token_count=len(native.ids),max_row_tokens=max(b-a for a,b in zip(native.offsets,native.offsets[1:])),
        native_first_label_classes=dict(Counter(v[2] for v in targets.values())),old_teacher_routes=dict(old_routes),
        premise_decisions=sum(aux_lens.values()),min_max_premise_prefix_tokens=[min(aux_lens),max(aux_lens)],
        legacy_loader_error={'class':'KeyError','missing_original_scene':rejected},actual_CPU_forward=readouts))
    print(s0.sha(p),flush=True)


if __name__=='__main__':main()
