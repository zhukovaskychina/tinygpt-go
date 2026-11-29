import unittest
from score_counterfactual import summarize


class ScoreTests(unittest.TestCase):
    def cases(self):
        return [dict(id=str(i), question=str(i), answer=gold, counterfactual_group='cf',
                     group='connected', semantic_scene='world'+str(i//2), task='size', proof_depth=1,
                     query_subject='a' if i%2==0 else 'b', query_object='b' if i%2==0 else 'a',
                     question_negated=False)
                for i,gold in enumerate(('是','否','否','是'))]

    def predictions(self, rows, labels):
        return dict(answer_format='direct',results=[dict(case=row,generated='答案：'+label+'。',
                    predicted=label,correct=label==row['answer'],stop_reason='stop')
                    for row,label in zip(rows,labels)])

    def test_query_shortcut_exposed_by_fact_pairs(self):
        rows=self.cases();report=self.predictions(rows,['是','否','是','否'])
        result=summarize(rows,report)
        self.assertEqual(result['accuracy'],[2,4])
        self.assertEqual(result['same_query_different_facts_all_correct'],[0,2])
        self.assertEqual(result['complete_parent_cohorts'],[0,1])

    def test_complete_correct_and_duplicate_missing_rejected(self):
        rows=self.cases();report=self.predictions(rows,[r['answer'] for r in rows])
        result=summarize(rows,report)
        self.assertEqual(result['same_query_different_facts_all_correct'],[2,2])
        self.assertEqual(result['same_facts_different_queries_all_correct'],[2,2])
        self.assertEqual(result['connected_source_groups_all_correct'],[1,1])
        with self.assertRaises(ValueError):summarize(rows,dict(report,results=report['results'][:-1]))
        with self.assertRaises(ValueError):summarize(rows,dict(report,results=report['results']+[report['results'][0]]))

    def test_generation_and_claimed_score_must_agree(self):
        rows=self.cases();report=self.predictions(rows,[r['answer'] for r in rows])
        report['results'][0]['generated']='答案：是。补充'
        with self.assertRaises(ValueError):summarize(rows,report)

    def test_binary_size_does_not_accept_third_class(self):
        rows=self.cases();report=self.predictions(rows,['无法确定','否','否','是'])
        result=summarize(rows,report)
        self.assertEqual(result['valid_fields'],4)
        self.assertEqual(result['valid_class_fields'],3)
        self.assertEqual(result['accuracy'],[3,4])

    def test_three_way_size_requires_explicit_inventory(self):
        rows=self.cases();rows[0]['answer']='无法确定';rows[0]['proof_depth']=None
        report=self.predictions(rows,[r['answer'] for r in rows])
        with self.assertRaises(ValueError):summarize(rows,report)
        result=summarize(rows,report,size_three_way=True)
        self.assertEqual(result['accuracy'],[4,4])
        self.assertEqual(result['valid_class_fields'],4)
        self.assertEqual(result['minimum_support']['unknown'],[1,1])


if __name__=='__main__':unittest.main()
