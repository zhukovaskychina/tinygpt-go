"""Use real training-reader evidence for the final corpus shares and budget."""
import collections,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent;REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'scripts'))
from course_row_contract import sha
from course_content_budget import student_budget

def load(p):return json.loads(p.read_text(encoding='utf-8'))
def main():
    merged=load(ROOT/'merge-report.json');checked=load(ROOT/'reader-check/verification.json');frozen=load(ROOT/'reader-check/trainer-plan-only/frozen.json');manifest=load(ROOT/'export-v2/manifest.json');post=load(ROOT/'input-manifest.json')
    total=frozen['content_budget']['gate_semantic_content_characters'];known=frozen['sources']['knowledge']['content_budget']['gate_semantic_content_characters'];ratio=known/total
    if checked['actual_trainer_plan_only_exit_code']!=0 or known/total<=620762/45983537 or not 360000<=merged['new_effective_content']<=360400 or sum(checked['checked_rows'].values())!=manifest['exported_rows']:raise ValueError('actual training reader / target ratio failed')
    budget=student_budget({'dim':384,'layers':9,'heads':12,'context':2048,'vocab_size':checked['joint_snapshot_vocab_characters']+2,'gelu':True})
    if total<budget['minimum_semantic_content_characters']:raise ValueError('budget shortfall')
    report={**merged,'actual_training_reader_checked':True,'effective_content_characters':total,'knowledge_effective_content_characters':known,'knowledge_effective_content_ratio':ratio,'knowledge_row_ratio':checked['checked_rows']['knowledge']/manifest['exported_rows'],'architecture_reference_budget':budget,'actual_encoder_checked_rows':sum(checked['checked_rows'].values()),'actual_trainer_plan_only_exit_code':0,'max_actual_inputs':checked['max_actual_inputs'],'student_training_started':False,'training_ready':False,'deployment':False,'sha256':{'export_manifest':sha(ROOT/'export-v2/manifest.json'),'reader_verification':sha(ROOT/'reader-check/verification.json'),'input_manifest':sha(ROOT/'input-manifest.json'),'teacher_candidates':sha(ROOT/'collected/outputs/candidates.jsonl')}}
    (ROOT/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    samples=load(ROOT/'samples.json');text=['# 常识扩充样例','',f'按用户要求仅保留新增180万字符目标的20%，约36万字符。真实新增语料，教师生成而非学生表现。有效内容占比{ratio:.3%}。课程设计为4领域×6年级×10主题，实际覆盖见合并报告；未做全面独立事实认证。','']
    for domain,row in samples.items():
        text+=[f'## {domain}（{row["metadata"]["grade"]}年级）','',f'主题：{row["metadata"]["topic"]}','']
        for message in row['messages']:text += [f'**{message["role"]}**：{message["content"]}','']
    (ROOT/'samples.md').write_text('\n'.join(text)+'\n',encoding='utf-8');print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
