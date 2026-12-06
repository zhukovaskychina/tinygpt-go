"""Summarize the selected frozen run, actual reader evidence, and sample gallery."""
import collections
import json
import re
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent;REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'scripts'))
from course_content_budget import student_budget
from course_row_contract import canonical,digest,sha


def load(path):return json.loads(path.read_text(encoding='utf-8'))
def main():
    run=ROOT/'full-pass-v4';report=load(run/'report.json');checked=load(ROOT/'reader-check-v4/verification.json');frozen=load(ROOT/'reader-check-v4/trainer-plan-only/frozen.json')
    counts=collections.Counter();pools=collections.defaultdict(collections.Counter);accepted=collections.Counter()
    quarantined_ids={json.loads(line)['candidate']['id'] for line in (run/'quarantine.jsonl').open(encoding='utf-8')}
    for line in (run/'repairs.jsonl').open(encoding='utf-8'):
        r=json.loads(line);kind='model_text_changed' if r['before_messages']!=r['after_messages'] else 'annotation_only'
        counts[kind]+=1;pool=r['source']['id'].split(':',1)[0];pools[pool][kind]+=1
        if r['new_id'] not in quarantined_ids:accepted[kind]+=1
        if not r.get('before_answer_spans') and r.get('after_answer_spans'):counts['answer_annotation_added']+=1
    samples=load(ROOT/'audit-initial-samples.json');wanted={s['id']:s for s in samples};after={}
    for filename in load(run/'export/manifest.json')['files']:
        for line in (run/'export'/filename).open(encoding='utf-8'):
            row=json.loads(line);original=row.get('metadata',{}).get('mechanical_repair',{}).get('original_id',row['id'])
            if original in wanted:after[original]=row
    # Full originals are in immutable files, not reconstructed from excerpts.
    full_original={}
    for sample in samples:
        with Path(sample['file']).open(encoding='utf-8') as source:
            full_original[sample['id']]=next(json.loads(line) for i,line in enumerate(source,1) if i==sample['line'])
    gallery=['# 六能力及辅助能力：固定种子真实样本，修前与修后','',
             '种子20261204；每个数据池均匀抽一条。以下是数据原文，不是学生模型生成结果。六核心能力对应dialogue/essay/tools/math/reasoning/cot；其余四池附在后面。未标出修改不代表内容通过全面语义审查。','']
    statuses={'dialogue':'已定点改写助手回复，去掉无据情绪推断与重复夸赞；用户轮次保留。','essay':'已定点修正标题与拿筷子的动作衔接。','tools':'参数schema统一为inputSchema；调用参数、返回值、ID保持不变，非真实MCP在线运行。','math':'已展开通分步骤并逐式验算，最终值不变。','reasoning':'无需修改模型文本：该题为直接反向关系，不能据此证明多跳能力。','cot':'已去掉不必要的链式说法与无关事实，最终结论不变。','user_state':'本条未修改；这只是上下文信息记忆语料，不能证明外部持久记忆。','reading':'已修正阅读类别与原文“找到/照到”错字；童话不按科学常识判错。','knowledge':'本条未修改；常识覆盖与事实正确性未被机械检查全面认证。','poetry':'本条未修改；古诗记忆语料不等于均衡的小学课程。'}
    for sample in samples:
        original=full_original[sample['id']];fixed=after.get(sample['id'])
        gallery+=['## '+sample['pool'],'',statuses[sample['pool']],'',f"来源：`{sample['file']}:{sample['line']}`；原ID：`{sample['id']}`。",'']
        for title,row in [('修前',original),('修后',fixed)]:
            gallery+=['### '+title,'']
            if row is None:gallery+=['隔离待处理，未进入候选集。',''];continue
            if title=='修后' and row['messages']==original['messages']:gallery+=['模型可见文本与修前相同；如有标注调整，见账本。',''];continue
            messages=row.get('wire_messages',row['messages'])
            for message in messages:
                gallery+=[f"**{message['role']}**：{message['content']}",'']
    (ROOT/'samples-before-after.md').write_text('\n'.join(gallery)+'\n',encoding='utf-8')
    config={'dim':384,'layers':9,'heads':12,'context':2048,'vocab_size':checked['joint_snapshot_vocab_characters']+2,'gelu':True}
    budget=student_budget(config);actual=frozen['content_budget']['gate_semantic_content_characters']
    summary={'selected_run':'full-pass-v4','source_rows':report['source_rows'],'exported_rows':report['exported_rows'],'quarantined_rows':report['quarantined_rows'],'changed_rows_including_annotations':report['changed_rows'],'changes':dict(counts),'accepted_changes':dict(accepted),'changes_by_pool':pools,'rules':report['rules'],'finding_confidence_counts_not_error_rates':report['confidence'],'grammar_coverage':report['coverage'],'effective_content_characters':actual,'architecture_reference_budget':budget,'budget_surplus':actual-budget['minimum_semantic_content_characters'],'actual_encoder_rows':sum(checked['checked_rows'].values()),'actual_trainer_plan_only_exit_code':checked['actual_trainer_plan_only_exit_code'],'max_actual_inputs':checked['max_actual_inputs'],'knowledge_coverage_warning':'63.1% of knowledge rows are character attributes; life/social/broader language coverage remains thin. No blind reweighting performed.','semantic_review':'partial targeted inspected edits plus explicit closed grammars; no full semantic approval','student_training_started':False,'training_ready':False,'deployment':False,'sha256':{'manifest':sha(run/'export/manifest.json'),'reader_report':sha(ROOT/'reader-check-v4/verification.json'),'rules':sha(REPO/'scripts/course_quality_rules.py'),'driver':sha(REPO/'scripts/audit_repair_course.py'),'patches':sha(ROOT/'inspected-patches.json')}}
    if summary['actual_encoder_rows']!=report['exported_rows'] or summary['actual_trainer_plan_only_exit_code'] or summary['budget_surplus']<0:raise ValueError('reader or budget gate failed')
    (ROOT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(canonical(summary))
if __name__=='__main__':main()
