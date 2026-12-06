#!/usr/bin/env python3
"""Append vocabulary and context without reinterpreting the old flat layout.

Old token logits are preserved (FP32 tolerance for different GEMM widths), not
old probabilities/greedy: extra head rows change the softmax candidate set.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import random
import sys


def parameter_count(c):
    d,v=c['dim'],c['vocab_size']
    return v*d+c['context']*d+c['layers']*(12*d*d+4*d)+2*d+d*v


def split_flat(payload):
    c=payload['config']; d,v=c['dim'],c['vocab_size']; w=payload['weights']
    if len(w)!=parameter_count(c): raise ValueError('invalid old flat parameter count')
    a=v*d; b=a+c['context']*d; h=len(w)-d*v
    return dict(token=w[:a],position=w[a:b],body=w[b:h],head=w[h:])


def migrate_payload(old, additions, context, seed):
    if old.get('byte_fallback'): raise ValueError('byte fallback migration is not supported')
    c=old['config']; d=c['dim']; v=c['vocab_size']; vocab=list(old['vocabulary'])
    if v!=len(vocab)+2 or len(set(vocab))!=len(vocab): raise ValueError('invalid character vocabulary')
    if context<c['context']: raise ValueError('context cannot shrink')
    seen=set(vocab)
    for char in additions:
        if char not in seen: vocab.append(char); seen.add(char)
    nv=len(vocab)+2; parts=split_flat(old); rng=random.Random(seed)
    init=lambda n:[rng.gauss(0,.02) for _ in range(n)]
    token=parts['token']+init((nv-v)*d)
    pos=parts['position']+init((context-c['context'])*d)
    head=[]
    for i in range(d): head.extend(parts['head'][i*v:(i+1)*v]+init(nv-v))
    cfg=dict(c,vocab_size=nv,context=context)
    version=4 if cfg.get('gelu') else (3 if cfg.get('alibi') else 1)
    result=dict(version=version,config=cfg,vocabulary=''.join(vocab),weights=token+pos+parts['body']+head)
    exact=(token[:v*d]==parts['token'] and pos[:c['context']*d]==parts['position']
           and all(head[i*nv:i*nv+v]==parts['head'][i*v:(i+1)*v] for i in range(d)))
    return result,dict(old_parameters=len(old['weights']),new_parameters=len(result['weights']),
                       old_vocab=v,new_vocab=nv,old_context=c['context'],new_context=context,
                       all_old_values_exact=exact,seed=seed,
                       new_initialization='Python random.Random(seed).gauss(0,0.02)',
                       probability_caveat='New head rows change softmax normalization and may change greedy output.')


def verify_torch(old,new):
    import torch
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
    from torch_gpt import GPT
    torch.manual_seed(0)
    a,b=GPT(old['config']),GPT(new['config'])
    a.load_flat(old['weights']); b.load_flat(new['weights']); a.eval(); b.eval()
    inputs=torch.tensor([[i%old['config']['vocab_size'] for i in range(min(17,old['config']['context']))]])
    with torch.no_grad():
        x=a(inputs); y=b(inputs)[...,:old['config']['vocab_size']]
    torch.testing.assert_close(x,y,rtol=2e-5,atol=2e-6)
    flat=torch.tensor(new['weights'],dtype=torch.float32)
    equal=torch.equal(flat,torch.tensor(b.flat(),dtype=torch.float32))
    if not equal: raise ValueError('Go flat transpose/roundtrip failed')
    return dict(max_old_logit_abs_error=(x-y).abs().max().item(),flat_roundtrip_fp32_equal=equal,
                probe_tokens=inputs.tolist(),device='cpu',dtype='fp32')


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def write_meta(path,payload):
    temp=Path(str(path)+'.partial')
    temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    temp.replace(path)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--init',required=True); ap.add_argument('--vocab',required=True)
    ap.add_argument('--context',type=int,default=2048); ap.add_argument('--seed',type=int,default=20261203)
    ap.add_argument('--out',required=True); ap.add_argument('--verify-torch',action='store_true')
    args=ap.parse_args(); out=Path(args.out)
    if out.exists() or Path(str(out)+'.meta.json').exists(): raise FileExistsError(out)
    if out.parent.resolve()==(Path(__file__).resolve().parents[1]/'out').resolve():
        raise ValueError('experimental migration must use a new experiment subdirectory, not production out/*.json')
    started=datetime.now().astimezone().isoformat()
    out.parent.mkdir(parents=True,exist_ok=True)
    meta_path=Path(str(out)+'.meta.json')
    meta=dict(description='Append-only vocabulary/context migration; no training',deployment=False,
              started_at=started,status='starting',init=dict(path=args.init),vocab_source=dict(path=args.vocab),
              code_sha256=sha(__file__))
    write_meta(meta_path,meta);print('started_at='+started+' status=starting',flush=True)
    try:
        old=json.loads(Path(args.init).read_text(encoding='utf-8'))
        raw=Path(args.vocab).read_text(encoding='utf-8')
        if Path(args.vocab).suffix=='.json':
            raw=json.loads(raw)
            if isinstance(raw,dict):raw=raw['vocabulary']
        if not isinstance(raw,(str,list)):raise ValueError('vocabulary must be text/string/list of characters')
        if isinstance(raw,list) and any(not isinstance(c,str) or len(c)!=1 for c in raw):raise ValueError('invalid character list')
        result,proof=migrate_payload(old,raw,args.context,args.seed)
        if args.verify_torch:proof['torch_verification']=verify_torch(old,result)
        # Stage the entire serialization first; failed validation/export never
        # leaves a partial checkpoint under its selected final filename.
        partial=Path(str(out)+'.partial')
        with partial.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,allow_nan=False)
        partial.replace(out)
        meta.update(status='finished',finished_at=datetime.now().astimezone().isoformat(),
                    init=dict(path=args.init,sha256=sha(args.init)),vocab_source=dict(path=args.vocab,sha256=sha(args.vocab)),
                    checkpoint_sha256=sha(out),migration=proof)
    except BaseException as exc:
        meta.update(status='stopped' if isinstance(exc,KeyboardInterrupt) else 'failed',
                    stopped_at=datetime.now().astimezone().isoformat(),error_type=type(exc).__name__,error=str(exc))
        raise
    finally:
        write_meta(meta_path,meta)
        print('finished_at='+datetime.now().astimezone().isoformat()+' status='+meta['status'],flush=True)


if __name__=='__main__':main()
