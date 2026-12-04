import copy
import json
from pathlib import Path
import tempfile
import unittest
import urllib.parse

import freeze_belle_viewer as f


class SnapshotTests(unittest.TestCase):
    def plan(self):
        return dict(dataset='BelleGroup/multiturn_chat_0.8M',source_revision_required=f.REVISION,config='default',split='train',
                    expected_total_rows=1000,length=100,offsets=[0,100],expected_rows=200)
    def response(self,offset):
        return dict(partial=False,num_rows_total=1000,rows=[dict(row_idx=offset+i,truncated_cells=[],row=dict(instruction='Human:合成测试',input='',output='合成答')) for i in range(100)])
    def test_all_boundaries_reject_version_partial_missing_rows_truncation_and_reordering(self):
        plan=self.plan();headers=[('x-revision',f.REVISION)];body=self.response(0)
        self.assertEqual(len(f.validate_page(plan,0,200,headers,json.dumps(body).encode())),100)
        with self.assertRaises(ValueError):f.validate_page(plan,0,200,[('x-revision','wrong')],json.dumps(body).encode())
        for mutate in [lambda b:b.update(partial=True),lambda b:b.update(num_rows_total=999),
                       lambda b:b['rows'].pop(),lambda b:b['rows'][0].update(truncated_cells=['output']),
                       lambda b:b['rows'][0].update(row_idx=1)]:
            bad=copy.deepcopy(body);mutate(bad)
            with self.assertRaises(ValueError):f.validate_page(plan,0,200,headers,json.dumps(bad).encode())

    def test_timeout_one_retry_existing_page_not_refetched_and_partial_not_complete(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);plan=root/'plan.json';plan.write_text(json.dumps(self.plan()))
            calls=[]
            def fetch(url,timeout):
                self.assertEqual(timeout,15);self.assertEqual(urllib.parse.urlparse(url).path,'/rows');calls.append(url)
                if len(calls)==1:raise TimeoutError('injected network timeout')
                offset=int(urllib.parse.parse_qs(urllib.parse.urlparse(url).query)['offset'][0])
                return 200,[('x-revision',f.REVISION)],json.dumps(self.response(offset)).encode(),url
            a=f.run(plan,root/'snapshot',max_pages=1,fetch=fetch,workers=4)
            self.assertFalse(a['all_planned_pages_complete']);self.assertEqual(len(calls),2)
            b=f.run(plan,root/'snapshot',max_pages=1,fetch=lambda *a:(_ for _ in ()).throw(AssertionError('redownload')))
            self.assertEqual(b['verified_existing_pages'],1);self.assertFalse(b['all_planned_pages_complete'])
            c=f.run(plan,root/'snapshot',fetch=fetch)
            self.assertTrue(c['all_planned_pages_complete']);self.assertEqual(len(calls),3)
            self.assertEqual(len((root/'snapshot/records.source.jsonl').read_text().splitlines()),200)
            prior=plan.read_bytes();plan.write_text(json.dumps(dict(self.plan(),length=50)))
            with self.assertRaises(ValueError):f.run(plan,root/'snapshot',fetch=fetch)
            self.assertNotEqual(prior,plan.read_bytes())


if __name__=='__main__':unittest.main()
