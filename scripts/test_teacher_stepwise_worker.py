import unittest

import teacher_stepwise_worker as worker


class StepwiseAuthoringTests(unittest.TestCase):
    def test_only_actual_rolling_answers_are_visible_and_metadata_never_enters_prompt(self):
        row = {'system':'线上文字学习伙伴', 'metadata':{'gold':'金标不能喂入', 'expected_reply':'8元'}}
        history = [{'role':'user','content':'请复述我上一句。'},
                   {'role':'assistant','content':'实际上一轮模型答错了。'},
                   {'role':'user','content':'请重新想想。'}]
        actual = worker.visible_input(row, history)
        self.assertEqual(actual[2]['content'], '实际上一轮模型答错了。')
        self.assertNotIn('金标不能喂入', worker.canonical(actual))
        self.assertNotIn('8元', worker.canonical(actual))
        actual[1]['content'] = '改副本'
        self.assertEqual(history[0]['content'], '请复述我上一句。')

    def test_raw_reply_is_not_silently_flattened_or_fake_stopped(self):
        class Tok:
            def decode(self, values, skip_special_tokens):
                return ''.join(map(chr, values))
        text, ids, stop = worker.unpack_reply([65,10,66,1,99], {1}, Tok())
        self.assertEqual((text, ids, stop), ('A\nB', [65,10,66], 'eos'))
        self.assertEqual(worker.unpack_reply([65,66], {1}, Tok())[2], 'length')

    def test_polluted_history_is_rejected_instead_of_cleaned_and_reused(self):
        with self.assertRaises(ValueError):
            worker.visible_input({'system':'学习伙伴'}, [dict(role='user',content='问题'),
                dict(role='assistant',content='实际输出【对话】内容'),dict(role='user',content='继续')])


if __name__ == '__main__':
    unittest.main()
