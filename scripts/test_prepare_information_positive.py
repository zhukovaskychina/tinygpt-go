import json
import unittest
from prepare_information_positive import select_positive


class PositiveViewTests(unittest.TestCase):
    def test_verbatim_filter_no_target_or_question_rewrite(self):
        rows=[]
        for negated in (False,True):
            for label in ('是','否','无法确定'):
                rows.append(dict(task='information',curriculum_step=1,question_negated=negated,
                                 answer=label,id=str(len(rows)),counterfactual_group='one',split='train',answer_format='direct'))
        raw=b''.join((json.dumps(row,ensure_ascii=False)+'\n').encode() for row in rows)
        selected,parsed=select_positive(raw,'train','direct',expected_cohort_rows=3)
        self.assertEqual(selected,b''.join(raw.splitlines(keepends=True)[:3]))
        self.assertEqual([row['id'] for row in parsed],['0','1','2'])

    def test_malformed_polarity_split_and_incomplete_cohort_rejected(self):
        row=dict(task='information',curriculum_step=1,question_negated='false',answer='是',
                 id='one',counterfactual_group='one',split='train',answer_format='direct')
        with self.assertRaises(ValueError):select_positive((json.dumps(row)+'\n').encode(),'train','direct')
        row['question_negated']=False;row['split']='dev'
        with self.assertRaises(ValueError):select_positive((json.dumps(row)+'\n').encode(),'train','direct')
        row['split']='train'
        with self.assertRaises(ValueError):select_positive((json.dumps(row)+'\n').encode(),'train','direct')


if __name__=='__main__':unittest.main()
