"""Review only new non-authored operations; inherit exact independent baselines."""
import difflib
from datetime import datetime
from pathlib import Path
from review_writing_v8_last76 import sha, tsha, dig, rows, canon, write

BASE = Path('data/balanced-writing-v1/body-batch-v13')
FIVE = BASE / '1051-1100-root-followup5-v1/pairs.actual5.candidate.jsonl'
ONE = BASE / '1001-1050-root-1022-followup1-v1/pairs.actual1.candidate.jsonl'
ROOT_REVIEW = BASE / '1051-1100-legacy22-root-independent-v1/reviews.actual22.joint.jsonl'
MY_REVIEW = BASE / '1001-1050-root25-legacy-independent-v1/reviews.actual25.nonauthor-joint.jsonl'
OUT = BASE / 'root-followups6-legacy-new-operations-independent-v1'
EXPECTED = {
    str(FIVE): 'ff5fcaa9ea487c809a92f41d3ea205b983bb8dc1ce21e2a80a6ba93aa11cb62e',
    str(ONE): '3a7a1d3db4611feeaf8042a5c2b2b8b54d37fa2b3b86877730cec483f5dab0f1',
    str(ROOT_REVIEW): '68ade1b6bb7b32c4e4a8fc4dfc46ba3d9ed30c306749918f95f99c610d7df9f2',
    str(MY_REVIEW): '196bad618548e81f7480dcf46b3ac1c8a4b901815d2ae50ee8bd8e11e52ba537',
}


def main():
    assert not OUT.exists()
    for path, expected in EXPECTED.items(): assert sha(Path(path)) == expected
    root_review = {r['sequence']: (i, r) for i, r in enumerate(rows(ROOT_REVIEW), 1)}
    my_review = {r['sequence']: (i, r) for i, r in enumerate(rows(MY_REVIEW), 1)}
    receipts = []
    for path in (FIVE, ONE):
        for number, row in enumerate(rows(path), 1):
            seq = row['sequence']; old = row['prior_body_raw']; new = row['body_raw']
            assert tsha(old) == row['prior_body_raw_sha256'] and tsha(new) == row['body_raw_sha256']
            prior_path = Path(row['prior_candidate_file'])
            assert sha(prior_path) == row['prior_candidate_file_sha256']
            prior = rows(prior_path)[row['prior_candidate_line'] - 1]
            assert prior['sequence'] == seq and prior['parent_document_id'] == row['parent_document_id']
            assert prior.get('body_after_raw', prior.get('body_raw')) == old
            if path == FIVE:
                assert row['full_prior_legacy_candidate'] == prior
                baseline_path = ROOT_REVIEW; baseline_line, baseline = root_review[seq]
                assert baseline['full_legacy_candidate'] == prior
                assert baseline['body_raw_sha256'] == tsha(old)
            else:
                baseline_path = MY_REVIEW; baseline_line, baseline = my_review[seq]
                assert row['full_prior_root_candidate'] == prior
                assert baseline['full_current_candidate'] == prior
                assert baseline['current_body_sha256'] == tsha(old)
            assert row['question'] == prior['question'] and tsha(row['question']) == row['question_sha256']
            assert ''.join(new.splitlines()) == row['derived_single_paragraph_body']
            assert tsha(row['derived_single_paragraph_body']) == row['derived_single_paragraph_sha256']
            staged = old; op_proof = []
            for op in row['operations_from_prior']:
                a = op['start']; before = op['before']; after = op['after']
                assert staged[a:a + len(before)] == before
                h = tsha(staged); staged = staged[:a] + after + staged[a + len(before):]
                op_proof.append(dict(**op, previous_text_sha256=h, current_text_sha256=tsha(staged)))
            assert staged == new
            for op in reversed(row['operations_from_prior']):
                a = op['start']; after = op['after']
                assert staged[a:a + len(after)] == after
                staged = staged[:a] + op['before'] + staged[a + len(after):]
            assert staged == old
            changes = [dict(tag=t, before=old[a:z], after=new[j:k], before_start=a, before_end=z, after_start=j, after_end=k)
                       for t, a, z, j, k in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if t != 'equal']
            mechanical = seq in (1053, 1063, 1093)
            if mechanical:
                assert all(x['before'] == '"' and x['after'] == '”' for x in changes)
                assert len(changes) == (2 if seq == 1063 else 1)
                assert baseline['body_semantic_review_pass'] is True
                observation = '仅把ASCII闭引号换中文闭引号，共此篇实际字符数；其他全文逐字不变。继承root非作者全文内容批准，不重复宣称我又审了整篇，也不把格式小修叫重大语义错。'
            elif seq == 1094:
                assert [(op['before'], op['after']) for op in row['operations_from_prior']] == [
                    ('虽然故事没有写完所有的对话', '虽然梗概没有展开具体的对话'),
                    ('故事留白了很多后续', '梗概没有交代许多后续')]
                observation = '新两处将可见材料限定为梗概，不再断言未提供完整故事的对话或后续缺失；与Q提供的材料范围相符。新操作及上下文已读，旧改稿底稿由root本轮全文审身份继承。'
            elif seq == 1096:
                assert [(op['before'], op['after']) for op in row['operations_from_prior']] == [('这些细节故事里没细说', '这些细节梗概里没细说')]
                observation = '新词将未知细节的来源范围限于梗概；周围如果看门人不在等是假设，不反称原结局未见人。只批准此次新范围名词，未以此前底稿编辑身份自批旧段。'
            else:
                assert seq == 1022
                assert row['operations_from_prior'][0]['after'] == '听到的却是一阵阵干扰，而他盼望的，是一段不被打断的宁静。'
                observation = '新句分别说明听到干扰、盼望宁静，解决原那所指误接；未改琴声双方需要或已约时间。继承本人先前非编辑者25全文审，只核此次新措辞及上下文，不重复全文25。'
            assert '\r' not in new + row['question']
            receipts.append(dict(sequence=seq, parent_document_id=row['parent_document_id'],
                                  decision='accept_format_equivalent' if mechanical else 'accept_new_scope_or_wording_operations',
                                  observation=observation, candidate_reference=dict(file=str(path), sha256=sha(path), line=number, row_canonical_sha256=dig(row)),
                                  prior_candidate_reference=dict(file=str(prior_path), sha256=sha(prior_path), line=row['prior_candidate_line'], row_canonical_sha256=dig(prior)),
                                  prior_independent_full_read_reference=dict(file=str(baseline_path), sha256=sha(baseline_path), line=baseline_line, row_canonical_sha256=dig(baseline), decision=baseline['decision']),
                                  source_grade=row['full_source_input']['job']['metadata']['grade'],
                                  source_genre=row['full_source_input']['job']['metadata']['genre'],
                                  source_scope=row['full_source_input']['job']['metadata']['artifact_scope'],
                                  question_unchanged=True, question_sha256=row['question_sha256'],
                                  before_body_sha256=tsha(old), current_body_sha256=tsha(new),
                                  new_operation_replay=op_proof, full_character_diff=changes,
                                  actual_new_operations_and_surrounding_context_read=True,
                                  independently_reread_entire_body_this_followup=False,
                                  baseline_editor_was_this_reviewer=path == FIVE,
                                  new_operations_author='root', reviewer='Codex /root/legacy_review AI non-author of these new operations; not human/expert certification',
                                  baseline_not_self_approved=True, new_operations_pass=True, no_candidate_modified=True,
                                  new_fulltext_reviews_count=0, new_parent_count=0, student_codec_and_stop_gate=None,
                                  training_ready=False, deployment=False,
                                  reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    assert len(receipts) == 6 and len({r['sequence'] for r in receipts}) == 6
    OUT.mkdir()
    p = OUT / 'reviews.actual6.new-operations.jsonl'
    with p.open('x', encoding='utf8', newline='\n') as stream:
        for row in receipts: stream.write(canon(row) + '\n')
    summary = dict(finished_at=datetime.now().astimezone().isoformat(), current_versions=6,
                   mechanical_format_equivalent_versions=3, format_only_changed_characters=4,
                   scope_or_wording_versions=3, semantic_new_spans=4, total_new_operations=8,
                   all_operations_forward_reverse_and_exact_prior_SHA_replayed=True,
                   repeated_fulltext_reviews=0, new_parents=0, receipt_sha256=sha(p),
                   training_ready=False, deployment=False)
    write(OUT / 'summary.json', summary); print(canon(summary))


if __name__ == '__main__': main()
