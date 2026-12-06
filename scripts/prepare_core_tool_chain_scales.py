"""Draft a fixed-budget increase in multi-call tool supervision."""

import argparse
import array
import hashlib
import json
import math
from pathlib import Path
import sys


REPO=Path(__file__).resolve().parents[1]
COURSE=REPO/'out/elementary-core-optimization-20261205-v1'
EXPECTED='54c14b44e979f0d8d46e8c0c778c4f1c17be7e4499e0a3ac0c4e440fc7b020a2'


def double_chain_mass(base,chains):
    included=list(zip(base,chains,strict=True))
    if any(not math.isfinite(value) or value<0 for value in base):
        raise ValueError('invalid frozen row weight')
    part=math.fsum(value for value,is_chain in included if is_chain)
    total=math.fsum(base)
    if not part:
        return list(base)
    if 2*part>=total:
        raise ValueError('doubling would remove simple or no-call coverage')
    remainder=(total-2*part)/(total-part)
    result=[value*(2 if is_chain else remainder) for value,is_chain in included]
    assert math.isclose(math.fsum(result),total,abs_tol=1e-8,rel_tol=1e-12)
    return result


def sha(data):
    return hashlib.sha256(data).hexdigest()


def frozen_file(descriptor):
    path=REPO/'out'/descriptor['path'].removeprefix('/root/autodl-tmp/')
    data=path.read_bytes()
    if sha(data)!=descriptor['sha256']:
        raise ValueError(f'frozen input changed: {path}')
    return data


def is_chain(row):
    calls=sum(item['role']=='assistant' and item['content'].lstrip().startswith('{') and
              set(json.loads(item['content']))=={'call_id','name','arguments'} for item in row['wire_messages'])
    return calls>1


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    payload=(COURSE/'package/manifest.training.json').read_bytes()
    if sha(payload)!=EXPECTED:
        raise ValueError('unexpected parent course')
    manifest=json.loads(payload)
    packed=args.out/'package'
    (packed/'scales').mkdir(parents=True,exist_ok=False)
    evidence={}
    for name,pool in manifest['pools'].items():
        if pool['capability']!='tools':
            continue
        flags=[is_chain(json.loads(line)) for line in frozen_file(pool).splitlines()]
        descriptor=pool['objective_scales']
        scales=array.array('d')
        scales.frombytes(frozen_file(descriptor))
        if sys.byteorder!='little':
            scales.byteswap()
        assert len(scales)==len(flags)==pool['rows']
        before=math.fsum(x for x,y in zip(scales,flags,strict=True) if y)
        if not before:
            continue
        adjusted=double_chain_mass(scales,flags)
        after=math.fsum(x for x,y in zip(adjusted,flags,strict=True) if y)
        assert math.isclose(after,2*before,abs_tol=1e-9) and all((x==0)==(y==0) for x,y in zip(scales,adjusted,strict=True))
        new=array.array('d',adjusted)
        if sys.byteorder!='little':
            new.byteswap()
        path=packed/'scales'/f'{name}.f64le'
        with path.open('xb') as stream:
            stream.write(new.tobytes())
        evidence[name]=dict(rows=pool['rows'],scale_total=math.fsum(scales),old_multi_mass=before,new_multi_mass=after,
                            old_sha256=descriptor['sha256'],new_sha256=sha(new.tobytes()))
        descriptor.update(path='/root/autodl-tmp/'+args.out.name+'/package/scales/'+path.name,sha256=sha(new.tobytes()),mode='double-multi-call')
    assert set(evidence)=={'tools.new','tools.long.new'}
    manifest.update(experiment=args.out.name,gates_passed=False,formal_execution_authorized=False,deployment=False,
                    tool_chain_control=dict(parent_manifest_sha256=EXPECTED,by_source=evidence,student_updates=0))
    with (packed/'manifest.training.json').open('x',encoding='utf-8') as stream:
        json.dump(manifest,stream,ensure_ascii=False,indent=2)
    print(json.dumps(evidence,ensure_ascii=False))


if __name__=='__main__':
    main()
