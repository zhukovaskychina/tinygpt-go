import math
import unittest
from course_learning_units import body_tokens, learning_scales, coefficient, should_observe_checkpoint


def row(work,text,category='other',history=None):
    return dict(source_document_id=work,category=category,messages=history or [dict(role='user',content='请回答'),dict(role='assistant',content=text)])


class LearningUnitTests(unittest.TestCase):
    def test_stopped_or_final_snapshot_does_not_relaunch_regular_checkpoint_eval(self):
        self.assertTrue(should_observe_checkpoint('course.step1024.json',1024))
        self.assertFalse(should_observe_checkpoint('course.stopped.step1024.json',1024))
        self.assertFalse(should_observe_checkpoint('mixed-final.json',1024))
        self.assertFalse(should_observe_checkpoint('course.step100.json',100))

    def test_full_work_gets_explicit_mass_instead_of_question_count(self):
        rows=[row('a','天地玄黄','tang300_recitation')]+[row('a','天') for _ in range(9)]+[row('b','宇宙洪荒','tang300_recitation'),row('b','宇')]
        scales=learning_scales(rows,range(12),'poem-work',.8)
        self.assertAlmostEqual(sum(scales),12)
        self.assertAlmostEqual(sum(scales[i] for i in (0,10))/12,.8)
        self.assertAlmostEqual(sum(scales[:10])/12,.5)
        self.assertAlmostEqual(sum(scales[10:])/12,.5)

    def test_body_token_measure_uses_only_selected_reply_not_long_history(self):
        r=row('a','unused',history=[dict(role='user',content='u'),dict(role='assistant',content='x'*500),dict(role='user',content='v'),dict(role='assistant',content='短文')])
        r['supervised_message_indices']=[3]
        self.assertEqual(body_tokens(r),2)
        self.assertEqual(learning_scales([r,row('b','abcd')],[0,1],'body-token'),[2/3,4/3])

    def test_excluded_history_rows_have_zero_mass_and_no_renormalized_visit(self):
        scales=learning_scales([row('a','a'*900),row('b','b'),row('c','ccc')],[1,2],'body-token')
        self.assertEqual(scales,[0,.5,1.5])
        p=dict(steps=3,pools={'x':dict(visits=4)},pool_weights={'x':.2})
        self.assertAlmostEqual(sum(coefficient(p,'x',i,scales) for _ in range(2) for i in (1,2))/3,.2)

    def test_symbolic_equal_row_measure_does_not_reintroduce_answer_length_bias(self):
        scales=learning_scales([row('a','是'),row('b','否'),row('c','无法确定')],range(3),'row')
        self.assertEqual(scales,[1,1,1])

    def test_missing_full_work_and_invalid_policies_are_rejected(self):
        with self.assertRaises(ValueError):learning_scales([row('a','x')],[0],'poem-work',.8)
        for eligible in ([],[0,0],[-1],[1]):
            with self.subTest(eligible=eligible),self.assertRaises(ValueError):learning_scales([row('a','x')],eligible,'row')
        for mass in (0,1,float('nan')):
            with self.subTest(mass=mass),self.assertRaises(ValueError):learning_scales([row('a','x','tang300_recitation'),row('a','y')],[0,1],'poem-work',mass)


if __name__=='__main__':unittest.main()
