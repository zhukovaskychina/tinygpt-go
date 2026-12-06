import json
import tempfile
import unittest
from pathlib import Path

import build_elementary_comprehensive as course


class ComposerTests(unittest.TestCase):
    def write(self, root, name, rows):
        path = root/name
        path.write_text(''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in rows), encoding='utf-8')
        return path

    def row(self, question, answer='好', cap='chat', **metadata):
        return {'capability':cap, **metadata, 'messages':[{'role':'user','content':question},{'role':'assistant','content':answer}]}

    def fixture(self, root):
        broad = self.write(root, 'broad.jsonl', [self.row('【对话】你好'), self.row('你好'),
            self.row('书中写着【对话】，是什么意思？'), self.row('第二个问题'), self.row('长文本', '甲'*2100)]
            +[self.row(f'独立问题{i}') for i in range(12)])
        poetry = self.write(root,'poetry.jsonl',[self.row('请背诵诗甲。','甲诗全文',cap='poetry',poem_id='poem-a'),self.row('请背诵诗乙。','乙诗全文',cap='poetry',poem_id='poem-b')])
        core = self.write(root,'core.jsonl',[self.row('1+1等于多少？','2',cap='math',core_fact='1+1')])
        units = self.write(root,'units.jsonl',[self.row(f'{i}米等于多少厘米？',str(i*100),cap='math') for i in range(2,20)])
        vocab=root/'vocab.json';vocab.write_text('{"vocabulary":"甲乙0123456789"}',encoding='utf-8')
        persona=root/'persona.json';persona.write_text('{"name":"甲","city":"乙","grade":"一年级","father":"丙"}',encoding='utf-8')
        return broad,poetry,core,units,vocab,persona

    def test_natural_mandatory_dedup_context_and_units_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);b,p,c,u,v,persona=self.fixture(root)
            result=course.build_course(b,p,c,None,[],v,persona,root/'out',unit_path=u, expected_poems=2)
            rows=[json.loads(s) for s in (root/'out/train.jsonl').read_text(encoding='utf-8').splitlines()]
            questions=[r['messages'][0]['content'] for r in rows]
            self.assertEqual(questions.count('你好'),1)
            self.assertIn('书中写着【对话】，是什么意思？',questions)
            self.assertNotIn('长文本',questions)
            self.assertEqual({r['poem_id'] for r in rows if r['subject']=='poetry'},{'poem-a','poem-b'})
            self.assertIn('1+1等于多少？',questions)
            self.assertLessEqual(result['subjects'].get('units',{}).get('row_share',0),.1)
            self.assertLessEqual(result['subjects'].get('units',{}).get('content_token_share',0),.1)
            self.assertGreater(result['subjects']['units']['rows'],0)
            self.assertFalse(result['readiness']['training_ready'])
            new=json.loads((root/'out/vocabulary.json').read_text(encoding='utf-8'))['vocabulary']
            self.assertTrue(new.startswith('甲乙0123456789'))
            self.assertIn('诗',new)

    def test_heldout_exclusion_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);b,p,c,u,v,persona=self.fixture(root)
            ev=self.write(root,'dev.jsonl',[self.row('【对话】你好')])
            course.build_course(b,p,c,None,[ev],v,persona,root/'out',expected_poems=2)
            self.assertNotIn('你好',[r['messages'][0]['content'] for r in map(json.loads,(root/'out/train.jsonl').read_text(encoding='utf-8').splitlines())])
            with self.assertRaises(FileExistsError):course.build_course(b,p,c,None,[ev],v,persona,root/'out',expected_poems=2)

    def test_reading_span_repaired_without_truncation(self):
        row=course.reading_row('甲乙丙丁','谁在乙后面？',[{'text':'丙','answer_start':0}],'qa-1')
        self.assertEqual(row['messages'][1]['content'],'丙')
        self.assertEqual(row['gold_span']['answer_start'],2)
        self.assertTrue(row['gold_span']['recomputed'])
        with self.assertRaises(ValueError):course.reading_row('甲乙','问',[{'text':'不存在','answer_start':0}],'bad')

    def test_optional_conflicts_reject_both_and_all_user_turns_normalize(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);b,p,c,u,v,persona=self.fixture(root)
            rows=[self.row('35除以2是多少？','17余1',cap='math'),self.row('35除以2是多少？','17.5',cap='math')]
            multi=self.row('【工具】第一步','好',cap='tools')
            multi['messages']+=self.row('【对话】第二步','好')['messages']
            rows.append(multi);b=self.write(root,'conflicted.jsonl',rows)
            report=course.build_course(b,p,c,None,[],v,persona,root/'out',expected_poems=2)
            selected=[json.loads(s) for s in (root/'out/train.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertNotIn('35除以2是多少？',[r['messages'][0]['content'] for r in selected])
            self.assertEqual(report['conflict_groups'],1)
            tool=next(r for r in selected if r['capability']=='tools')
            self.assertEqual(tool['messages'][0]['content'],'第一步')
            self.assertEqual(tool['messages'][2]['content'],'第二步')

    def test_same_opening_different_later_contexts_both_survive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);b,p,c,u,v,persona=self.fixture(root)
            rows=[]
            for state in ('甲状态','乙状态'):
                row=self.row('第一步','好',cap='tools')
                row['messages']+=self.row(state,state)['messages'];rows.append(row)
            b=self.write(root,'multi.jsonl',rows)
            report=course.build_course(b,p,c,None,[],v,persona,root/'out',expected_poems=2)
            self.assertEqual(report['subjects']['tools']['rows'],2)
            self.assertEqual(report['conflict_groups'],0)

    def test_conservative_essay_footer_cleanup(self):
        for original,want in [('学习。1083','学习。'),('正文2026年','正文2026年'),
                              ('学习。字数：546个字','学习。'),('学习。(825)','学习。'),
                              ('学习。987字','学习。'),('故事发生在2026','故事发生在2026')]:
            cleaned,removed,ambiguous=course.clean_essay_footer(original)
            self.assertEqual(cleaned,want)
            if original!=want:self.assertTrue(removed)

    def test_total_wordcount_marker_does_not_leave_dangling_prefix(self):
        for original in ('学习。总字数：532','学习。（总字数：６５８）'):
            cleaned,removed,ambiguous=course.clean_essay_footer(original)
            self.assertEqual(cleaned,'学习。')
            self.assertTrue(removed)

    def test_real_units_schema_without_capability_is_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);b,p,c,u,v,persona=self.fixture(root)
            actual_units=[]
            for line in u.read_text(encoding='utf-8').splitlines():
                row=json.loads(line);row.pop('capability');row['task']='units';actual_units.append(row)
            u=self.write(root,'real-units.jsonl',actual_units)
            report=course.build_course(b,p,c,None,[],v,persona,root/'out',unit_path=u,expected_poems=2)
            self.assertGreater(report['subjects']['units']['rows'],0)

    def test_raw_reading_replaces_broad_reading_and_keeps_span(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);b,p,c,u,v,persona=self.fixture(root)
            broad=[json.loads(s) for s in b.read_text(encoding='utf-8').splitlines()]
            broad.append(self.row('旧阅读问法','丙',cap='reading',id='cmrc-TRAIN_1'))
            b=self.write(root,'reading-broad.jsonl',broad)
            raw=root/'cmrc_train.json'
            raw.write_text(json.dumps({'data':[{'paragraphs':[{'context':'甲乙丙丁','qas':[{'id':'TRAIN_1','question':'乙后面是什么？','answers':[{'text':'丙','answer_start':0}]}]}]}]},ensure_ascii=False),encoding='utf-8')
            report=course.build_course(b,p,c,raw,[],v,persona,root/'out',expected_poems=2)
            rows=[json.loads(s) for s in (root/'out/train.jsonl').read_text(encoding='utf-8').splitlines()]
            reading=[r for r in rows if r['subject']=='reading']
            self.assertEqual(len(reading),1)
            self.assertEqual(reading[0]['source_qa_id'],'TRAIN_1')
            self.assertEqual(reading[0]['gold_span']['answer_start'],2)
            self.assertEqual(report['rejections']['broad']['replaced_by_raw_cmrc_train'],1)

    def test_internal_linebreaks_rejected_and_mandatory_linebreak_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);b,p,c,u,v,persona=self.fixture(root)
            invalid=[self.row('第一行\n第二行'),self.row('普通问','第一段\r第二段')]
            b=self.write(root,'newlines.jsonl',invalid)
            report=course.build_course(b,p,c,None,[],v,persona,root/'out',expected_poems=2)
            self.assertEqual(report['rejections']['broad']['internal_newline_not_supported_by_go_dialog'],2)
            self.assertTrue(all(not course.valid_messages(r['messages']) for r in invalid))
            bad_poem=self.row('背诵','甲诗\n正文',cap='poetry',poem_id='poem-bad')
            p=self.write(root,'bad-poem.jsonl',[bad_poem])
            with self.assertRaisesRegex(ValueError,'mandatory.*newline'):
                course.build_course(b,p,c,None,[],v,persona,root/'mandatory-out',expected_poems=1)


if __name__=='__main__':unittest.main()
