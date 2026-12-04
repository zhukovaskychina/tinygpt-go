import copy
import unittest
import build_pinyin_foundation_pilot as p


class FoundationTests(unittest.TestCase):
    def test_reference_school_units_without_controversial_initial_final_split(self):
        for value in ['zhī','rì','zì','yī','wū','yú','yuè','yuán','yún','yīng']:
            self.assertEqual(p.oracle('whole',value),'是整体认读音节。')
        for value in ['yā','wǒ','wá','lǜ','nǚ','bā','huā']:
            self.assertEqual(p.oracle('whole',value),'不是整体认读音节。')
        for value in ['jū','quē','xuǎn','xún','yú','yuè']:
            self.assertEqual(p.oracle('umlaut',value),'表示ü。')
        for value in ['lù','kū','chūn','lún']:
            self.assertEqual(p.oracle('umlaut',value),'表示u。')
        self.assertEqual(p.oracle('standalone','ü'),'yu。')
        self.assertEqual(p.oracle('standalone','ia'),'ya。')
        with self.assertRaises(ValueError):p.oracle('umlaut','nǚ')
        with self.assertRaises(ValueError):p.oracle('whole','shi')
        with self.assertRaises(ValueError):p.oracle('whole','shīxué')
        with self.assertRaises(ValueError):p.oracle('initial','yī')

    def test_real_finite_source_rows_are_bound_and_mutation_is_detected(self):
        rows=p.build_rows(p.read_rows(p.SOURCE))
        self.assertEqual(len(rows),69)
        self.assertEqual(len({r['learning_objective_id'] for r in rows}),69)
        self.assertTrue(all(p.validate_row(r) for r in rows))
        for r in rows:
            span=r['answer_spans'][0];answer=r['messages'][1]['content']
            target=answer[span['start']:span['end']]
            self.assertTrue(target in {'是','不是','ü','u','没有','yi','wu','yu','ya','wo'})
        bad=copy.deepcopy(rows[0]);bad['messages'][1]['content']='不是整体认读音节。'
        with self.assertRaises(ValueError):p.validate_row(bad)
        self.assertTrue(all(r['metadata']['training_ready'] is False for r in rows))


if __name__=='__main__':unittest.main()
