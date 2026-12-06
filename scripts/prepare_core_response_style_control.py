"""Build a comprehensive control package with the validated math answer styles."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


REPO = Path(__file__).resolve().parents[1]
PARENT = REPO/'out/elementary-core-optimization-20261205-v1'
RESPONSE_SOURCE = REPO/'data/elementary-algorithm-response-contract-v1'
SOURCE_MANIFEST_SHA = '8760a4197b7d3f1313276609eb704e2613010f5003ccc51a208bd2a97aaa6459'
PARENT_MANIFEST_SHA = '54c14b44e979f0d8d46e8c0c778c4f1c17be7e4499e0a3ac0c4e440fc7b020a2'
COMPONENT = 'math.algorithm.core'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def canonical(row):
    return hashlib.sha256(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def records(path):
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            yield json.loads(line)


def dump(path,value):
    with path.open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2)


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def rewrite(old, replacement, descriptor):
    expected = dict(old)
    for key in ('package_source','readiness_scope'):
        expected.pop(key)
    expected['training_ready'] = False
    governed = {'format','messages','answer_spans'}
    require({k:v for k,v in expected.items() if k not in governed} ==
            {k:v for k,v in replacement.items() if k not in governed}, 'source identity or unchanged metadata differs')
    require(old['messages'][0] == replacement['messages'][0], 'the user question changed')
    answer = old['answer']
    require(replacement['format'] == 'direct' and replacement['messages'][1]['content'] == f'答案：{answer}。' and
            replacement['answer_spans'] == [dict(message_index=1,start=3,end=3+len(answer))], 'incorrect direct answer or span')
    result = dict(old)
    for key in governed:
        result[key] = replacement[key]
    result['package_source'] = dict(descriptor,original_row_sha256=canonical(replacement))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    parent_path = PARENT/'package/manifest.training.json'
    source_path = RESPONSE_SOURCE/'manifest.json'
    if sha(parent_path)!=PARENT_MANIFEST_SHA or sha(source_path)!=SOURCE_MANIFEST_SHA:
        raise ValueError('source or parent manifest drift')
    parent = json.loads(parent_path.read_bytes())
    source = json.loads(source_path.read_bytes())
    declaration = source['files']['train']
    actual = RESPONSE_SOURCE / declaration['path']
    if sha(actual)!=declaration['sha256']:
        raise ValueError('replacement source differs from its verified bytes')
    direct = {r['id']:(i,r) for i,r in enumerate(records(actual),1) if r['metadata']['view']=='natural'}
    if len(direct)!=declaration['direct_rows']:
        raise ValueError('expected one direct row per fact')
    folder = args.out.resolve()
    (folder/'package/train').mkdir(parents=True,exist_ok=False)
    target = folder/'package/train'/f'{COMPONENT}.jsonl'
    location = '/root/autodl-tmp/'+folder.name+'/package/train/'+target.name
    sys.path.insert(0,str(PARENT/'scripts'))
    from course_content_budget import ContentAudit
    budget = ContentAudit()
    ids = set()
    source_identity = str(actual)

    def absorb(row):
        if row['id'] in ids:
            raise ValueError(f'duplicate course row: {row["id"]}')
        ids.add(row['id'])
        budget.add(row)

    for name, info in parent['pools'].items():
        old_path = REPO/'out'/info['path'].removeprefix('/root/autodl-tmp/')
        if sha(old_path)!=info['sha256']:
            raise ValueError(f'changed frozen pool: {name}')
        before = len(ids)
        if name == COMPONENT:
            with target.open('x',encoding='utf-8') as stream:
                for row in records(old_path):
                    line, replacement = direct.pop(row['id'])
                    row = rewrite(row,replacement,dict(path=source_identity,sha256=declaration['sha256'],line=line))
                    absorb(row)
                    stream.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
            info.update(path=location,sha256=sha(target))
        else:
            for row in records(old_path):
                absorb(row)
        if len(ids)-before != info['rows']:
            raise ValueError(f'changed row count: {name}')
    if direct:
        raise ValueError('reserved training inventory was not preserved')
    parent['source_registry'][declaration['sha256']] = dict(path=source_identity,paths=[source_identity],replay_class='new')
    accounting = budget.report()
    parent['content_characters'] = accounting['content_characters']
    parent['experiment'] = folder.name
    parent['formal_execution_authorized'] = False
    parent['gates_passed'] = False
    parent['deployment'] = False
    parent['response_style_control'] = dict(parent_manifest_sha256=PARENT_MANIFEST_SHA,source_manifest_sha256=SOURCE_MANIFEST_SHA,
                                          changed_pool=COMPONENT,changed_rows=declaration['direct_rows'],
                                          scope='Format-only candidate. The unchanged pool plan, priors, weights, proof targets and row IDs are inherited. Fresh runtime evaluation is required.')
    dump(folder/'package/manifest.training.json',parent)
    dump(folder/'content-budget.json',accounting)
    minimum = parent['student_budget']['minimum_semantic_content_characters']
    if accounting['gate_semantic_content_characters']<minimum:
        raise ValueError('changed course falls below frozen content budget')
    print(json.dumps(dict(out=str(folder),rows=len(ids),changed_rows=declaration['direct_rows'],
                          content_gate_count=accounting['gate_semantic_content_characters'],
                          manifest_sha256=sha(folder/'package/manifest.training.json'),deployment=False),ensure_ascii=False))


if __name__=='__main__':
    main()
