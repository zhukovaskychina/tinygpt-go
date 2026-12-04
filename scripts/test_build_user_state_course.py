import copy
import unittest

import build_user_state_course as build
import validate_user_state_course as validate


PERSONA = {'name': '乌拉尔的野兔', 'city': '上海', 'grade': '三年级', 'father': 'zhukovasky'}


def ms(*texts):
    return [{'role': 'user' if i % 2 == 0 else 'assistant', 'content': text} for i, text in enumerate(texts)]


class UserStateTests(unittest.TestCase):
    def test_fixed_xiaoming_doudou_and_update(self):
        messages = ms('我叫小明，我的小狗叫豆豆。你能记住吗？', '记住了。',
                      '我的小狗叫什么名字？', '你的小狗叫豆豆。',
                      '更正一下，我的小狗现在叫团团。', '好的，我按最新的信息记住了。',
                      '那我叫什么名字？', '你叫小明。',
                      '我的小狗叫什么名字？', '你的小狗叫团团。')
        result = validate.replay_messages(messages, PERSONA)
        self.assertEqual(result['state'][('user', 'name')], '小明')
        self.assertEqual(result['state'][('user', 'pet_name')], '团团')
        self.assertEqual(len(result['queries']), 3)
        broken = copy.deepcopy(messages)
        broken[-1]['content'] = '我爸爸叫zhukovasky。'
        with self.assertRaisesRegex(ValueError, 'assistant'):
            validate.replay_messages(broken, PERSONA)

    def test_persona_and_pronoun_are_different_roles(self):
        messages = ms('我叫小明。我的同桌是小红。', '记住了。',
                      '她现在在图书馆。', '记住了。',
                      '我的同桌现在在哪里？', '你的同桌在图书馆。',
                      '我和你分别叫什么名字？', '你叫小明，我叫乌拉尔的野兔。')
        result = validate.replay_messages(messages, PERSONA)
        self.assertEqual(result['state'][('小红', 'location')], '图书馆')
        self.assertNotIn(('user', 'location'), result['state'])

    def test_retraction_is_unknown_not_old_value(self):
        validate.replay_messages(ms('我明天打算去公园。', '记住了。',
                                    '刚才的计划取消了，新计划还没定。', '好的，我按最新的信息记住了。',
                                    '我明天打算去哪里？', '目前还不能确定。'), PERSONA)

    def test_generated_coreference_has_explicit_local_antecedent(self):
        for i in range(100):
            row = build.make_scene(i, 'train', 'pronoun', '9-12', PERSONA)
            actor = row['target_state']['actor']
            initial = row['messages'][0]['content']
            self.assertRegex(initial, '我的同桌是' + actor + r'。[他她](?:现在在|刚去了)')
            for query in row['queries']:
                if query['pronoun']:
                    text = row['messages'][query['turn'] * 2]['content']
                    self.assertIn('我的同桌', text)
                    self.assertNotIn('她' if i % 2 else '他', text)

    def test_contradictory_gender_and_duplicate_object_holders_rejected(self):
        with self.assertRaisesRegex(ValueError, 'gender'):
            validate.replay_messages(ms('我的同桌是小红。她现在在公园。', '记住了。',
                                        '说回我的同桌，他现在在哪里？', '你的同桌在公园。'), PERSONA)
        with self.assertRaisesRegex(ValueError, 'holder'):
            validate.replay_messages(ms('小明正在替我保管篮球。', '记住了。',
                                        '小红正在替我保管篮球。', '记住了。'), PERSONA)

    def test_generated_state_slots_are_explicitly_single_valued(self):
        for variant in range(6):
            for actor in ('user', '小红'):
                self.assertIn('最喜欢', build.event_text(actor, 'preference', '游泳', variant))
            self.assertIn('只', build.event_text('user', 'plan', '公园', variant))
            self.assertIn('只有', build.event_text('小红', 'book', '故事书', variant))
            self.assertIn('只', build.event_text('小红', 'held_object', '篮球', variant))

    def test_generated_families_and_controlled_history(self):
        for family in build.FAMILIES:
            for bucket in build.BUCKETS:
                for i in range(3):
                    row = build.make_scene(i, 'dev', family, bucket, PERSONA)
                    validate.validate_row(row, PERSONA, build.ENTITY_POOLS)
                    if row['target_state']['value'] is not None:
                        controls = build.history_controls(row, PERSONA)
                        self.assertEqual([r['history_condition'] for r in controls], ['history', 'removed', 'swapped'])
                        for controlled in controls:
                            validate.validate_row(controlled, PERSONA, build.ENTITY_POOLS)
                        self.assertNotEqual(controls[0]['messages'][-1]['content'], controls[2]['messages'][-1]['content'])
                        reply = controls[1]['messages'][-1]['content']
                        self.assertTrue('没有告诉' in reply or '不能确定' in reply)

    def test_metadata_is_not_an_oracle(self):
        row = build.make_scene(1, 'train', 'pet_name', '3', PERSONA)
        broken = copy.deepcopy(row)
        broken['events'][0]['value'] = '伪造'
        with self.assertRaisesRegex(ValueError, 'metadata'):
            validate.validate_row(broken, PERSONA)
        broken = copy.deepcopy(row)
        broken['messages'][0]['content'] = broken['messages'][0]['content'].replace(row['events'][0]['value'], '另一个名字')
        with self.assertRaises(ValueError):
            validate.validate_row(broken, PERSONA)

    def test_entity_pool_length_and_stop_encoding(self):
        row = build.make_scene(12, 'train', 'topic_return', '9-12', PERSONA)
        summary = validate.validate_row(row, PERSONA, build.ENTITY_POOLS)
        self.assertLessEqual(summary['tokens'], 2048)
        self.assertTrue(summary['encoding']['eos_supervised'])
        self.assertEqual(summary['encoding']['assistant_count'], row['turns'])
        row['messages'][0]['content'] += '\n'
        with self.assertRaisesRegex(ValueError, 'CR/LF'):
            validate.validate_row(row, PERSONA)
        row = build.make_scene(12, 'train', 'user_name', '2', PERSONA)
        old = row['events'][0]['value']
        for message in row['messages']:
            message['content'] = message['content'].replace(old, build.ENTITY_POOLS['sealed'][0])
        with self.assertRaises(ValueError):
            validate.validate_row(row, PERSONA, build.ENTITY_POOLS)


if __name__ == '__main__':
    unittest.main()
