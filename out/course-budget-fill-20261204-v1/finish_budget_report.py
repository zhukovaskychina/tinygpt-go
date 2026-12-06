"""Use the real reader's content audit, never raw JSON or tool-schema byte totals."""
import json,re,sys
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parent;REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'scripts'))
from course_content_budget import student_budget
from course_row_contract import sha
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def main():
    checked=load(ROOT/'training-reader-check/verification.json');frozen=load(ROOT/'training-reader-check/trainer-plan-only/frozen.json');selection=load(ROOT/'selection-report.json');export=load(ROOT/'export-expanded/manifest.json')
    if checked['actual_trainer_plan_only_exit_code']!=0 or export['rejections']:raise ValueError('actual training reader/export check did not pass')
    config_path=REPO/'out/units-contract-20m-20261203/candidate/mixed-2026-12-03-163352-units-contract-v2-balanced-replay.json'
    with config_path.open(encoding='utf-8') as f:head=f.read(65536)
    original=json.loads(re.search(r'"config"\s*:\s*(\{[^{}]*\})',head)[1])
    projected={**original,'vocab_size':checked['joint_snapshot_vocab_characters']+2,'context':max(original['context'],2048)}
    budget=student_budget(projected);actual=frozen['content_budget']['gate_semantic_content_characters'];minimum=budget['minimum_semantic_content_characters']
    if actual<minimum:raise ValueError(f'content budget still insufficient: {actual} < {minimum}')
    prior=load(REPO/'out/unified-course-contract-20261204-v1/training-reader-with-natural/trainer-plan-only/frozen.json')['content_budget']['gate_semantic_content_characters']
    per_pool={k:{'rows':v['rows'],'effective_content_characters':v['content_budget']['gate_semantic_content_characters']} for k,v in frozen['sources'].items()}
    report={'status':'data_budget_satisfied_not_training_admission','finished_at':datetime.now().astimezone().isoformat(timespec='seconds'),'effective_content_characters':actual,'prior_effective_content_characters':prior,'net_added_effective_content_characters':actual-prior,'minimum_40m':40000000,'target_architecture_budget':budget,'budget_surplus_characters':actual-minimum,'architecture_reference_only_not_selected_training_init':str(config_path),'source_rows':export['source_rows'],'exported_rows':export['exported_rows'],'exact_duplicates_removed':export['exact_duplicate_rows_removed'],'format_rejections':export['rejections'],'pools':per_pool,'added_stock':{k:v['selected'] for k,v in selection['sources'].items()},'excluded_base_parent_groups':selection['base_blocked_parent_count'],'exclusions':selection['exclusions'],'complete_reasoning_groups_added':selection['sources']['reasoning']['complete_groups'],'reasoning_label_counts_added':selection['sources']['reasoning']['labels'],'actual_trainer_plan_only_exit_code':checked['actual_trainer_plan_only_exit_code'],'actual_encoder_checked_rows':checked['checked_rows'],'max_actual_inputs':checked['max_actual_inputs'],'answer_aux_rows':checked['answer_aux_rows'],'formal_training_gate_opened':False,'final_global_split_frozen':False,'final_vocab_and_init_frozen':False,'six_ability_model_eval_passed':False,'student_training_started':False,'deployment':False,'pool_loss_weights_unchanged':frozen['plan']['pool_weights'],'feasible_steps_not_selected':frozen['plan']['feasible_steps'],'content_audit':frozen['content_budget'],'sha256':{'selection':sha(ROOT/'selection-report.json'),'source_config':sha(ROOT/'sources.expanded.json'),'export_manifest':sha(ROOT/'export-expanded/manifest.json'),'reader_report':sha(ROOT/'training-reader-check/verification.json'),'real_trainer':checked['code_sha256']['trainer']}}
    with (ROOT/'budget-report.json').open('x',encoding='utf-8') as f:f.write(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ['status','effective_content_characters','prior_effective_content_characters','net_added_effective_content_characters','budget_surplus_characters','exported_rows','pools','student_training_started']},ensure_ascii=False))
if __name__=='__main__':main()
