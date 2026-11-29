import json
import unittest
from prepare_size_known import select_known


class KnownViewTests(unittest.TestCase):
    def fixture(self):
        return [dict(task='size',curriculum_step=1,split='train',answer_format='direct',answer=label,id=str(i),counterfactual_group='one')
                for i,label in enumerate(('是','否','否','是','无法确定','无法确定'))]

    def test_verbatim_complete_four_row_view(self):
        rows=self.fixture();raw=b''.join((json.dumps(r,ensure_ascii=False)+'\n').encode() for r in rows)
        selected,parsed=select_known(raw,1,'train','direct')
        self.assertEqual(selected,b''.join(raw.splitlines(keepends=True)[:4]));self.assertEqual(len(parsed),4)

    def test_missing_class_or_bad_split_rejected(self):
        rows=self.fixture();rows[0]['split']='dev'
        with self.assertRaises(ValueError):select_known(('\n'.join(json.dumps(r) for r in rows)+'\n').encode(),1,'train','direct')
        rows=self.fixture()[:-1]
        with self.assertRaises(ValueError):select_known(('\n'.join(json.dumps(r) for r in rows)+'\n').encode(),1,'train','direct')


if __name__=='__main__':unittest.main()
