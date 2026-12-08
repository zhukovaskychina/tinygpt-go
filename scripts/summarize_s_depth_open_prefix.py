"""Check frozen membership, native output IDs, CE and stop, then append the complete depth audit."""
from collections import Counter,defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

from compare_depth_orientation_scores import CORE,compare,sha

ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'out/reasoning-expansion/clean-goal-20261201/s-depth-open-stitched-20261202-v1'
DOC=ROOT/'docs/logs/2026-12-02-s-depth-three-through-nine-open-baseline.md'


def audit(out):
    load=lambda p:json.loads(p.read_bytes());end=load(out/'finished.json');selection=load(out/'selection.json')
    assert end['rows']==10752 and sha(out/'selection.json')==end['selection_sha256'];report={};table=[];total=0
    for h in range(3,10):
        saved=out/f'h{h}-comparison.json';persisted=load(saved)
        if 'per_panel_execution' in persisted:
            from resume_s_depth_open_cpu import make_comparison
            comp=make_comparison(out,h)
        else:comp=compare(out/f'tail-h{h}',out/f'direction-h{h}')
        assert sha(saved)==end['comparison_sha256'][str(h)] and comp==persisted
        for key,compkey,title in (('tail','old_tail_swap','旧换尾'),('direction','interior_direction','内部方向')):
            panel=f'{key}-h{h}';p=out/panel;rec=selection['panels'][panel];summary=load(p/'summary.json');raw=p/'raw.jsonl.gz';assert sha(raw)==summary['raw_sha256']
            d=hashlib.sha256();records=defaultdict(list);seen=set();format_ids={};ce_by=defaultdict(list)
            with gzip.open(raw,'rt',encoding='utf8') as f:
                for row in map(json.loads,f):
                    assert row['id'] not in seen;seen.add(row['id']);assert row['hops']==h
                    d.update(json.dumps([row['id'],row['question'],row['answer']],ensure_ascii=False,separators=(',',':')).encode()+b'\n')
                    stop=row['finish_reason'] in ('eos','newline');assert row['finish_reason'] in ('eos','newline','length')
                    assert row['gold_ids'][-2:]==[2,1] and row['correct']==(row['output_ids']==row['gold_ids'][:-2] and stop)
                    target='答案：'+row['answer']+'。';assert row['correct']==(row['raw']==target and stop)
                    format_ids[row['answer']]=row['gold_ids'][:-2]
                    records[row['cohort']].append(row);ce_by[row['cohort'],row['answer']].append(row['three_class_ce'])
            assert d.hexdigest()==rec['rendered_rows_sha256'] and len(seen)==768
            for cohort,rows in records.items():
                assert len(rows)==384 and {r['scene'] for r in rows}=={plan['id'] for plan in rec['plans']};gold=Counter(r['answer'] for r in rows);assert sorted(gold.values())==[128]*3
                counts=comp[compkey][cohort];stops=Counter(r['finish_reason'] for r in rows);exact=sum(r['correct'] for r in rows)
                form=sum(r['finish_reason'] in ('eos','newline') and r['output_ids'] in format_ids.values() for r in rows);assert exact==counts['exact'] and form==counts['format_and_stop']
                full=sum(r['answer_token_ce'][0] for r in rows)/384;ce={lbl:sum(v)/len(v) for (c,lbl),v in ce_by.items() if c==cohort};classes=sum(sum(v) for (c,lbl),v in ce_by.items() if c==cohort)/384
                assert abs(classes-counts['mean_conditional_CE'])<1e-12
                result={**counts,'actual_stops':dict(stops),'gold_counts':dict(gold),'conditional_ce_by_gold':ce,'full_vocab_first_ce':full}
                report[panel+'/'+cohort]=result;total+=len(rows)
                table.append(f"| {h} | {title} | {'熟名' if cohort=='familiar' else '公开生名'} | {counts['all48']}/8 | {counts['all16_changed']}/8 | {exact}/384 | {counts['changed_exact']}/128 | {form}/384 | {stops['newline']}/{stops['eos']}/{stops['length']} | {classes:.5f} | {full:.5f} |")
    assert total==10752;final={'checkpoint_sha256':'8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b','started_at':end['started_at'],'finished_at':end['finished_at'],'inputs_sha256':end['selection_sha256'],'rows':total,'cells':report,'raw_sha256':{k:sha(out/k/'raw.jsonl.gz') for k in selection['panels']}}
    data=(json.dumps(final,ensure_ascii=False,indent=2)+'\n').encode();dest=out/'independent-depth-audit.json'
    if dest.exists():assert dest.read_bytes()==data
    else:
        with dest.open('xb') as f:f.write(data)
    title='## 同一 S 权重的逐档结果';body=[title,'',f"评测于 {end['finished_at']} 结束。逐条核对 10,752 个 ID、题面、金标、实际输出 token 与停止状态，并从每个 48 问场景重建整组分数。`all16_changed` 要求两个名字视图、原始和改线两世界的四条应变查询全部正确。每行有 8 场、384 问，其中应变问题 128 问。条件 CE 用教师强制金标前缀，在三态首字‘是、否、无’内归一化；全表列保留完整词表首字 CE。",'', '| 跳数 | 题包 | 名字 | 全48 | 改变16 | 严格逐题 | 改变逐题 | 格式和停止 | 换行/EOS/到限 | 条件CE | 全表首字CE |','|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|',*table,'',f"选择与输入锁 SHA256 `{end['selection_sha256']}`。完整重算、每档逐类 CE 和全部 14 个原始输出 SHA256 写入 `independent-depth-audit.json`，SHA256 `{sha(dest)}`。复核命令 `python scripts/summarize_s_depth_open_prefix.py`。",'',f"状态为同权重、已打开的小样本起点已测完。28 个题包／深度／名字单元中，48 问全对合计 {sum(v['all48'] for v in report.values())}/224，全部应变查询正确合计 {sum(v['all16_changed'] for v in report.values())}/224。每对名字共享底图，这两个 224 是按名字分别计数的分母。推理机制的根因未定位。"]
    text=DOC.read_text(encoding='utf8');part='\n'.join(body)+'\n'
    if title in text:assert text.endswith(part)
    else:
        with DOC.open('a',encoding='utf8',newline='\n') as f:f.write('\n'+part)
    print(dest,sha(dest),flush=True)


if __name__=='__main__':audit(Path(sys.argv[1]) if len(sys.argv)>1 else DEST)
