import unittest
import json
from pathlib import Path
import tempfile
import urllib.parse
import prepare_belle_snapshot_candidates as b


class CandidateTests(unittest.TestCase):
    def test_roles_and_user_state_are_preserved(self):
        raw=dict(instruction='Human: 我叫小明，我的小狗叫豆豆。\nAssistant: 好的，记住了。\nHuman: 小狗叫什么？\nAssistant:',input='',output='你的小狗叫豆豆。')
        ms=b.parse(raw)
        self.assertEqual(ms[0],dict(role='user',content='我叫小明，我的小狗叫豆豆。'))
        self.assertEqual(ms[-1],dict(role='assistant',content='你的小狗叫豆豆。'))
        self.assertNotIn('assistant_identity_claim',b.classify(ms,[])[1])
        with self.assertRaises(ValueError):b.parse(dict(raw,instruction='Human: 一\nHuman: 二'))

    def test_every_message_marker_and_holdout_guard_unknown_heading_json_preserved(self):
        ms=[dict(role='user',content='学校故事【重点】'),dict(role='assistant',content='{"name":"book","args":{"a":2}}'),dict(role='user',content='继续讲学校故事'),dict(role='assistant',content='引用【工具】应隔离')]
        self.assertIn('task_marker',b.classify(ms,[])[1])
        self.assertIn('held_name',b.classify(ms,['学校故事'])[1])
        ms[-1]['content']='接着讲学校故事。'
        normalized,changes=b.singleline(ms)
        self.assertEqual(normalized,ms);self.assertFalse(changes)
        self.assertIn('【重点】',normalized[0]['content'])
        self.assertEqual(normalized[1]['content'],ms[1]['content'])

    def test_long_single_message_and_explicit_multiline_derivation(self):
        ms=[dict(role='user',content='学校'+('我今天很开心。'*30)),dict(role='assistant',content='听起来很开心。\n愿意讲讲原因吗？'),dict(role='user',content='同学帮了我。'),dict(role='assistant',content='可以具体向他表达感谢。')]
        revised,changes=b.singleline(ms)
        self.assertEqual(len(changes),1);self.assertIn('\n',ms[1]['content']);self.assertNotIn('\n',revised[1]['content'])
        self.assertNotIn('length',b.classify(ms,[])[1])
        ids,mask=b.encode(revised,'角色：固定背景。\n','学校')
        self.assertEqual(sum(mask),sum(len(m['content'])+1 for m in revised[1::2])+1)
        self.assertEqual(len(ids)-1,len('角色：固定背景。\n')+sum(len(m['content'])+3 for m in revised)+1)

    def test_partial_real_evidence_materialization_excludes_failed_page_and_refuses_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);plan=root/'plan.json'
            plan.write_text(json.dumps(dict(dataset='BelleGroup/multiturn_chat_0.8M',source_revision_required=b.f.REVISION,config='default',split='train',expected_total_rows=1000,length=100,offsets=[0,100],expected_rows=200,old_source_files={})))
            def fetch(url,timeout):
                offset=int(urllib.parse.parse_qs(urllib.parse.urlparse(url).query)['offset'][0])
                if offset==100:return 429,[('Retry-After','60')],b'rate limited',url
                raw=dict(instruction='Human: 我今天在学校画画。\nAssistant: 画了什么？\nHuman: 一棵小树。\nAssistant:',input='',output='愿意讲讲树叶的颜色吗？')
                return 200,[('x-revision',b.f.REVISION)],json.dumps(dict(partial=False,num_rows_total=1000,rows=[dict(row_idx=i,truncated_cells=[],row=raw) for i in range(100)])).encode(),url
            b.f.run(plan,root/'snapshot',fetch=fetch)
            vocab=root/'vocab.json';vocab.write_text(json.dumps('学校'))
            persona=root/'persona.json';persona.write_text(json.dumps(dict(name='固定角色',city='上海',grade='三年级',father='固定父亲')))
            held=root/'held.json';held.write_text(json.dumps(['留出标识'+str(i) for i in range(640)]))
            report=b.run(plan,root/'snapshot',root/'scan',root,vocab,persona,held)
            source=json.loads((root/'scan/source-manifest.json').read_text())
            self.assertEqual(source['completed_rows'],100);self.assertEqual(source['missing_offsets'],[100]);self.assertFalse(source['all_planned_pages_complete'])
            self.assertEqual(source['http_status_attempt_counts'],{'200':1,'429':2});self.assertTrue(source['rate_limit_retry_reset_fields_present'])
            self.assertEqual(report['candidate_rows'],1);self.assertFalse(report['training_ready'])
            body=root/'snapshot/pages/000000000/attempt-1.body';body.write_bytes(b'changed')
            with self.assertRaises(ValueError):b.run(plan,root/'snapshot',root/'tamper',root,vocab,persona,held)


if __name__=='__main__':unittest.main()
