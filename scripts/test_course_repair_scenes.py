import copy
import unittest
from build_course_repair_scenes import scene_rows
from validate_course_repair_scenes import verify


class SceneTests(unittest.TestCase):
    def test_three_location_states_and_both_formats_have_independent_support(self):
        rows=scene_rows(17,'train','location')
        self.assertEqual(len(rows),6)
        self.assertEqual({verify(r)['answer'] for r in rows},{'是','否','无法确定'})
        self.assertEqual({r['format'] for r in rows},{'direct','proof'})
        self.assertEqual(len({r['source_document_id'] for r in rows}),1)
        for row in rows:
            span=row['answer_spans'][0]
            self.assertEqual(row['messages'][1]['content'][span['start']:span['end']],row['answer'])
        bad=copy.deepcopy(rows[0]);bad['messages'][-1]['content']='无法确定'
        with self.assertRaises(ValueError):verify(bad)

    def test_tracking_follows_object_after_drop_not_person_final_position(self):
        for index in range(9):
            rows=scene_rows(index,'train','tracking')
            for row in rows:self.assertEqual(verify(row)['answer'],row['answer'])
        self.assertIn('放下',scene_rows(1,'train','tracking')[0]['messages'][0]['content'])

    def test_split_names_and_fact_ids_are_disjoint(self):
        train=scene_rows(3,'train','location');dev=scene_rows(3,'opened-dev','location')
        self.assertFalse(set(train[0]['metadata']['entities']) & set(dev[0]['metadata']['entities']))
        self.assertNotEqual(train[0]['fact_id'],dev[0]['fact_id'])

    def test_negative_fact_other_place_is_unknown_and_disjunction_excludes_outside(self):
        rows=scene_rows(1,'train','location')
        for row in rows:self.assertEqual(verify(row)['answer'],row['answer'])
        no,unknown=rows[2],rows[4]
        query_name=no['messages'][0]['content'].split('问题：')[1].split('在')[0]
        self.assertIn(query_name+'不在',unknown['messages'][0]['content'])
        self.assertEqual(unknown['answer'],'无法确定')
        for row in scene_rows(2,'train','location'):verify(row)


if __name__=='__main__':unittest.main()
