"""Evidence and editing boundaries for the real teacher pilot."""
import copy
from pathlib import Path
import unittest

from curate_stepwise_dialogue_course import read
from prepare_stepwise_dialogue_batch2 import scenes
from review_stepwise_pilot_v1 import RAW, SOURCE, verify_actual_inputs


class PilotAuditTest(unittest.TestCase):
    def test_edited_gold_does_not_replace_real_teacher_history(self):
        root=Path('data/stepwise-dialogue-course-v1/pilot-v1/content-review-v2')
        candidates=[r for _,r in read(root/'semantic-reviewed.candidates.jsonl')]
        self.assertEqual(len(candidates),10)
        for row in candidates:
            meta=row['metadata'];original=row['teacher_wire_messages'][1:]
            self.assertEqual([m for m in row['messages'] if m['role']=='user'],[m for m in original if m['role']=='user'])
            self.assertEqual(meta['true_rolling_teacher_history'],not meta['author_edits_applied'])
            self.assertTrue(meta['source_teacher_wire_true_rolling_history'])
            for edit in meta['edits']:
                ix=2*edit['assistant_turn']-1
                self.assertEqual(original[ix]['content'],edit['before'])
                self.assertEqual(row['messages'][ix]['content'],edit['after'])

    def test_blocked_output_cannot_have_a_following_input(self):
        source=next(r for _,r in read(SOURCE) if 'group-roles' in r['id'])
        records=[(line,r) for line,r in read(RAW) if r['trajectory_id']==source['id']]
        _,blocked=verify_actual_inputs(source,records)
        self.assertTrue(blocked)
        extra=copy.deepcopy(records[0]);extra[1]['turn']=2
        with self.assertRaisesRegex(ValueError,'continued after blocked'):
            verify_actual_inputs(source,records+[extra])

    def test_batch2_dependency_evidence_is_in_prior_user_not_future_or_assistant(self):
        seen=set()
        for slug,users,evidence,rule in scenes():
            self.assertNotIn(tuple(users),seen);seen.add(tuple(users))
            self.assertTrue(rule)
            for h,quote in evidence:
                self.assertLess(h,len(users));self.assertIn(quote,users[h-1])
        self.assertEqual(len(seen),40)


if __name__=='__main__':unittest.main()
