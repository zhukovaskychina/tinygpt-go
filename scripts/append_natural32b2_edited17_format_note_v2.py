"""Narrow pragmatic erratum; original artifact and actual rolling stay immutable."""
from pathlib import Path
from datetime import datetime
import json
from review_writing_v8_last76 import sha,tsha,dig,rows,canon,write

BASE=Path('data/stepwise-dialogue-course-v1/natural-everyday32-batch2-v1')
V1=BASE/'root-editorial-failed17-independent-v1'
OUT=BASE/'root-editorial-failed17-independent-v2'

def main():
    sp=V1/'scene-reviews.actual17.editorial.jsonl';tp=V1/'turn-reviews.actual102.editorial.jsonl'
    assert sha(sp)=='a18785624785dd6cbf150947b32e14dabc39fc48cd0c11c7f24cb4103ac04c90'
    assert sha(tp)=='c751d5b63fe8f6e4efb50c5e9994e282c8c87806c9d1c8eb37b8a98c2d778406'
    scenes=rows(sp);turns=rows(tp);now=datetime.now().astimezone().isoformat(timespec='seconds')
    s=next(r for r in scenes if r['scene_number']==14);t=next(r for r in turns if r['scene_number']==14 and r['turn']==5)
    assert t['current_user']=='我想把它们写成两行小句。' and '\n' not in t['current_editorial_output']
    final=next(r for r in turns if r['scene_number']==14 and r['turn']==6);assert len(final['current_editorial_output'].splitlines())==2
    old_scene_sha=dig(s);old_turn_sha=dig(t)
    t.update(response_boundary_pass=True,current_content_and_request_pass=True,review_note='T5承接用户想写成两行的愿望并说明两个句子的写法，并非只许交最终两行的明确输出边界，单行说明不再计硬格式失败。物理未分行照实备注；T6最终原样两行满足明示请求，仍需学生序列化门。',physical_two_lines_displayed=False,physical_two_lines_required_as_final_output_this_turn=False,pragmatic_scope_erratum_from_v1=True,v1_turn_row_sha256=old_turn_sha)
    s.update(decision='accept_editorial_semantics_serialization_hold',current_response_scope_all_turns_pass=True,current_strict_content_and_request_pass=True,serialization_note='T5仅说明两行写法，未实际逐行展示作语用备注，不再计硬格式失败。T6最终真实两行合请求；不能flatten掩盖，当前Go newline-stop序列化仍hold。',independent_current_all_request_review_pass=True,student_serialization_gate=None,current_student_full_strict_gate=None,pragmatic_scope_erratum_from_v1=True,v1_scene_row_sha256=old_scene_sha)
    assert all(r['substantive_content_and_latest_state_pass'] and r['current_content_and_request_pass'] for r in turns)
    held=json.loads(Path('data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf8'));assert len(held)==640
    for r in turns:
        assert tsha(r['current_editorial_output'])==r['current_output_sha256']
        for e in r['evidence']:assert r['current_editorial_output'][e['start']:e['end']]==e['quote']
        assert not any(n in r['current_editorial_output'] or n in r['current_user'] for n in held)
    OUT.mkdir(exist_ok=False)
    for name,values in [('scene-reviews.actual17.editorial.jsonl',scenes),('turn-reviews.actual102.editorial.jsonl',turns)]:
        with (OUT/name).open('x',encoding='utf8') as f:
            for r in values:f.write(canon(r)+'\n')
    erratum=dict(finished_at=now,scope='Only scene14 T5 request interpretation; no message byte or original real rolling metric changed',reason='T5表达愿望，助手可先说明写法；T6明确交最终两行且确实保留换行。区分语用/物理显示与学生newline-stop序列化。',v1_scene_file=str(sp),v1_scene_sha256=sha(sp),v1_turn_file=str(tp),v1_turn_sha256=sha(tp),affected_scene_row_sha256=old_scene_sha,affected_turn_row_sha256=old_turn_sha,complete102_not_reread_or_regenerated=True)
    write(OUT/'erratum.json',erratum)
    summary=dict(finished_at=now,full_current_dialogues_previously_read=17,full_current_turns_previously_read=102,new_full_dialogue_rereads=0,new_model_generations=0,explicit_assistant_edits_unchanged=39,current_editorial_semantics_and_response_request_accepted_scenes=17,current_editorial_semantics_and_response_request_accepted_turns=102,scene14_T5_single_line_explanation_is_pragmatic_note_not_hard_failure=True,scene14_T6_original_two_lines_preserved=True,serialization_hold_scenes=[14],all_student_encoder_and_stop_gates_pending=True,not_claiming_all17_pass_student_strict_gate=True,original_real_rolling_metrics_unchanged=dict(content=174,strict=169,turns=192,content_scenes=19,strict_scenes=15,scenes=32),scene_receipts_sha256=sha(OUT/'scene-reviews.actual17.editorial.jsonl'),turn_receipts_sha256=sha(OUT/'turn-reviews.actual102.editorial.jsonl'),erratum_sha256=sha(OUT/'erratum.json'),training_ready=False,deployment=False,new_scene_count=0)
    write(OUT/'summary.actual17.json',summary);print(canon(summary))

if __name__=='__main__':main()
