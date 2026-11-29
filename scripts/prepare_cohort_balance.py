"""Change sampling metadata only. Never reads predictions or runs a model."""
import argparse
import collections
import copy
import json
from pathlib import Path
from prepare_single_fact import canonical, digest

BASE=Path('data/reasoning-single-fact-semantic/v2')
BASE_HASH='9802d0577d55b6c300320d7307f37d272a63f76daf61368f9aada00bb0142acb'

def build_payloads():
    if digest((BASE/'manifest.json').read_bytes())!=BASE_HASH:raise ValueError('frozen base changed')
    manifest=json.loads((BASE/'manifest.json').read_bytes());payloads={}
    for name,entry in manifest['files'].items():
        original=(BASE/name).read_bytes()
        if digest(original)!=entry['sha256']:raise ValueError('base input changed')
        payload=original
        if name.endswith('/train.direct.jsonl'):
            rows=[json.loads(s) for s in original.splitlines()]
            for r in rows:
                if r['task']=='information':r['category']='semantic-'+r['contrast_kind']
                elif r['answer']=='无法确定':
                    if r['contrast_kind'] not in ('shared-endpoint','disjoint'):raise ValueError('unknown size cohort')
                    r['category']='size-unknown-'+r['contrast_kind']
                else:r['category']='size-label-'+r['answer']
            payload=(''.join(canonical(r)+'\n' for r in rows)).encode()
        payloads[name]=payload
    return payloads

def prepare(out):
    if out.exists():raise FileExistsError('preserve previous package')
    payloads=build_payloads();manifest=copy.deepcopy(json.loads((BASE/'manifest.json').read_bytes()))
    manifest.update(kind='metadata-only semantic cohort balanced sampling',base_manifest_sha256=BASE_HASH,
        generator_sha256=digest(Path(__file__).read_bytes()),
        sampling='uniform category then uniform row; information six semantic groups each1/6 => labels each1/3; size four groups each1/4 => yes1/4,no1/4,unknown1/2; categories excluded from model input')
    for name,payload in payloads.items():
        manifest['files'][name]['sha256']=digest(payload)
        if name.endswith('/train.direct.jsonl'):
            manifest['files'][name]['category_counts']=dict(collections.Counter(json.loads(s)['category'] for s in payload.splitlines()))
    payloads['manifest.json']=(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    payloads['README.md']=('''# 单事实语义组采样对照 v1

来自semantic/v2；只改训练category。全部4912个问题、gold、消息、世界、ID、fold和词表不变。
信息六语义组各1/6期望采样，三标签各1/3；大小四组各1/4，标签是/否/未知为1/4、1/4、1/2。
使用已有Go均匀category→均匀行采样；category不进入模型输入，不是运行时路由。
主开发、辅助开发、内部留出、persona和assignment逐字复制。不是新语料或新盲测。
只有在当前冻结semantic阶段结束仍弱才按docs/reasoning-cohort-balance-plan.md训练。
新Adam固定1000更新，最后一个模型完整测评，不按中途公开开发挑选。
纯Go/C7/64维/最大4096/direct贪心32；禁止运行时求解或生成答案修复。
''').encode()
    out.mkdir(parents=True)
    for name,payload in payloads.items():
        p=out/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(payload)
    return manifest

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True)
    m=prepare(parser.parse_args().out)
    print(json.dumps({k:v['category_counts'] for k,v in m['files'].items() if k.endswith('/train.direct.jsonl')},ensure_ascii=False))
