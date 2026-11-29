import unittest
from filter_babi_zh_prior_worlds import select_rows


class FilterTests(unittest.TestCase):
    def test_story_world_closure_and_balance(self):
        def row(i, story, world, answer):
            return dict(id=i, source_story_group=story, fact_scene=world,
                        root_source_world=world, answer=answer)
        rows = [row('a','old','w0','是'),row('b','other','w0','否'),
                row('c','keep1','w1','是'),row('d','keep2','w2','否'),row('e','keep3','w3','是')]
        result, stats = select_rows({'size-step1.train': rows}, {'old'})
        self.assertEqual({r['id'] for r in result['size-step1.train']}, {'c','d'})
        self.assertEqual(stats['removed_by_lineage'], 2)
        self.assertEqual(stats['removed_for_training_balance'], 1)
        self.assertEqual(len(rows),5)

    def test_no_implicit_holdout_edits(self):
        row=dict(id='x',source_story_group='old',fact_scene='w',root_source_world='w',answer='是')
        with self.assertRaises(ValueError):
            select_rows({'size-step1.holdout':[row]}, {'old'})


if __name__ == '__main__':
    unittest.main()
