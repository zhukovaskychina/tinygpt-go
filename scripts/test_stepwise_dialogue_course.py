import copy
from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
from prepare_stepwise_dialogue_course import build,digest
from curate_stepwise_dialogue_course import validate_episode


def actual_records(source,replies):
    messages=[{'role':'system','content':source['system']}];rows=[]
    for i,(user,reply) in enumerate(zip(source['users'],replies,strict=True),1):
        messages.append({'role':'user','content':user})
        raw={'trajectory_id':source['id'],'trajectory_sha256':digest(source),'turn':i,'input_messages':copy.deepcopy(messages),
             'input_sha256':digest(messages),'raw_text':reply,'finish_reason':'eos','prompt_tokens':100,'completion_tokens':20}
        rows.append((i,raw));messages.append({'role':'assistant','content':reply})
    return rows


class StepwiseCourseTests(unittest.TestCase):
    def source(self):
        with tempfile.TemporaryDirectory() as folder,redirect_stdout(io.StringIO()):return build(Path(folder)/'source')[0]

    def test_sixteen_trajectories_exact_quotas_and_real_user_evidence(self):
        with tempfile.TemporaryDirectory() as folder,redirect_stdout(io.StringIO()):sources=build(Path(folder)/'source')
        self.assertEqual(len(sources),16);self.assertEqual(sum(len(r['users']) for r in sources),60)
        for r in sources:
            for c in r['metadata']['turn_contracts']:
                for e in c['evidence']:
                    self.assertLess(e['user_turn'],c['turn']);self.assertIn(e['quote'],r['users'][e['user_turn']-1])

    def test_rolling_history_includes_actual_wrong_answer_not_gold(self):
        source=self.source();records=actual_records(source,['我猜现在有红色胶水。','我再想想。'])
        candidate=validate_episode(source,records)
        self.assertEqual(candidate['messages'][1]['content'],'我猜现在有红色胶水。')
        self.assertEqual(records[1][1]['input_messages'][2]['content'],'我猜现在有红色胶水。')
        self.assertFalse(candidate['training_ready'])
        self.assertEqual(candidate['metadata']['semantic_constraints_status'],'UNREVIEWED_REQUIRES_INDEPENDENT_FULL_DIALOGUE_AUDIT')

    def test_gold_or_edited_prior_assistant_hash_is_rejected(self):
        source=self.source();records=actual_records(source,['实际原始答复。','下一句。']);records[1][1]['input_messages'][2]['content']='被改成正确答案。'
        records[1][1]['input_sha256']=digest(records[1][1]['input_messages'])
        with self.assertRaisesRegex(ValueError,'actual rolling input hash'):validate_episode(source,records)

    def test_source_hash_duplicate_turn_and_length_stop_fail(self):
        source=self.source();records=actual_records(source,['第一句。','第二句。'])
        bad=copy.deepcopy(records);bad[0][1]['trajectory_sha256']='wrong'
        with self.assertRaisesRegex(ValueError,'source/hash'):validate_episode(source,bad)
        with self.assertRaisesRegex(ValueError,'duplicate'):validate_episode(source,[records[0],records[0],records[1]])
        bad=copy.deepcopy(records);bad[1][1]['finish_reason']='length'
        with self.assertRaisesRegex(ValueError,'not complete'):validate_episode(source,bad)

    def test_multiline_is_preserved_and_flagged_never_silently_flattened(self):
        source=self.source();records=actual_records(source,['先画图。\n再问老师。','需要胶水的部分先留着。'])
        candidate=validate_episode(source,records)
        self.assertIn('\n',candidate['messages'][1]['content'])
        self.assertTrue(candidate['metadata']['review_flags'])

    def test_marker_pollution_is_rejected_anywhere(self):
        source=self.source();records=actual_records(source,['这句里带有【对话】标记。','第二句。'])
        with self.assertRaisesRegex(ValueError,'task label'):validate_episode(source,records)

if __name__=='__main__':unittest.main()
