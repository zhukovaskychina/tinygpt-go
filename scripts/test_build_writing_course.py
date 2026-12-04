import json
import hashlib
from collections import Counter
from pathlib import Path
import tempfile
import unittest

import build_writing_course as writing

ROOT=Path(__file__).resolve().parents[1]


class WritingCourseTests(unittest.TestCase):
    def test_only_unambiguous_count_footers_are_removed(self):
        for tail in ('字数：１２３字', '字数123', '（共123字）', '123字', '123'):
            cleaned, edits = writing.clean_content('我带回了三颗种子。' + tail)
            self.assertEqual(cleaned, '我带回了三颗种子。')
            self.assertEqual(len(edits), 1)
        for text in ('我数到了123', '这次我考了100分。', '我读完第１２３页。', '我的号码是123。'):
            self.assertEqual(writing.clean_content(text), (text, []))

    def test_repeated_sentences_and_ambiguous_endings_are_quarantined(self):
        self.assertIn('repeated_sentence', writing.quality_flags('小猫回家了。' * 12, 2))
        self.assertIn('incomplete_ending', writing.quality_flags('这是没有结束的话', 3))
        self.assertNotIn('repeated_sentence', writing.quality_flags('春风吹过树梢。小鸟落在枝头。爸爸和我走到河边。', 1))

    def test_same_title_distinct_documents_are_allowed_and_derivatives_share_split(self):
        base = '星期天，我和爸爸去种树。我们挖好树坑，轻轻放进树苗。我扶正树干，爸爸填土。浇水以后，我在旁边立好小木牌。回家的时候，阳光照着嫩叶，我盼着它慢慢长大。'
        docs = [{'document_id':'a','body':base,'title':'种树'},
                {'document_id':'b','body':base.replace('星期天','星期六'),'title':'种树'},
                {'document_id':'c','body':'昨天我独自整理抽屉，把旧照片夹在相册里。照片背面写着爷爷的名字。我给爷爷打电话，他告诉我照片里的小桥如今已经修好了。','title':'种树'}]
        writing.assign_groups(docs)
        self.assertEqual(docs[0]['similarity_group'], docs[1]['similarity_group'])
        self.assertEqual(docs[0]['split'], docs[1]['split'])
        self.assertNotEqual(docs[0]['similarity_group'], docs[2]['similarity_group'])

    def test_grade_genre_coverage_requires_real_two_documents(self):
        docs = [{'grade':g,'genre':genre,'document_id':f'{g}-{genre}-{n}', 'quality_status':'authored_rubric_checked'}
                for g in range(1,7) for genre in writing.GENRES for n in range(2)]
        report = writing.coverage(docs)
        self.assertEqual(report['missing_cells'], [])
        self.assertEqual(len(report['cells']), 36)
        docs.pop()
        self.assertEqual(len(writing.coverage(docs)['missing_cells']), 1)

    def test_similar_article_with_inserted_prefix_stays_in_same_group(self):
        body='春天的早晨，我沿着青石小路走到河岸，看见柳枝拂过明亮的水面。远处的桥上有人提着竹篮走过，桥下的小船缓慢离开岸边。岸边一位老人正在收拾钓竿，他把没用完的鱼饵装进盒子，又把落在草地上的纸片捡进袋子。阳光渐渐照到脚边，我向老人挥手，带着新买的早点走回家。'
        docs=[{'document_id':'one','body':body},{'document_id':'two','body':'啊'+body}]
        writing.assign_groups(docs)
        self.assertEqual(docs[0]['similarity_group'],docs[1]['similarity_group'])

    def test_builder_preserves_full_text_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            authored=p/'authored.jsonl'
            body='清晨，我带着小水壶来到阳台。花盆里的泥土有些干，我慢慢浇水，没有把水倒在叶子上。过了一会儿，水从盆底流出来，我就停下了。窗外有小鸟叫，我看着绿绿的叶子，心里很高兴。妈妈说照顾植物要认真观察，不能天天浇很多水。我把水壶放好，明天还要来看看它。'
            authored.write_text(json.dumps({'document_id':'original-one','title':'浇花','grade':1,'genre':'记叙','body':body,'review':{'status':'authored_rubric_checked','note':'审题、情节与结尾已检查'}},ensure_ascii=False)+'\n',encoding='utf8')
            bnu=p/'bnu.jsonl'; bnu.write_text('',encoding='utf8')
            report=writing.build_course(bnu,authored,p/'out')
            docs=[json.loads(line) for line in (p/'out'/'documents.jsonl').read_text(encoding='utf8').splitlines()]
            self.assertEqual(docs[0]['body'],body)
            self.assertEqual(docs[0]['body_sha256'],writing.sha(body))
            self.assertFalse(report['training_ready'])
            with self.assertRaises(FileExistsError): writing.build_course(bnu,authored,p/'out')

    def test_real_authored_inventory_and_editorial_operations(self):
        rows=writing.load_rows(ROOT/'data/writing-course-v1-sources/authored.jsonl')
        self.assertEqual(len(rows),72)
        counts=Counter((r['grade'],r['genre']) for r in rows)
        self.assertEqual(set(counts.values()),{2})
        self.assertEqual(len(counts),36)
        self.assertEqual(len({r['body'] for r in rows}),72)
        self.assertEqual(sum(len(r['body']) for r in rows),17711)
        for row in rows:
            low,high=writing.GRADE_LENGTH_BANDS[row['grade']]
            self.assertTrue(low<=len(row['body'])<=high,row['document_id'])
            self.assertNotRegex(row['body'],r'[\r\n]')
        self.assertEqual(sum(bool(r.get('outline')) for r in rows),12)
        self.assertEqual(sum(bool(r.get('expansion_draft')) for r in rows),6)
        self.assertEqual(sum(bool(r.get('revision_draft')) for r in rows),6)
        # A concrete operation checks the editorial seam, not just JSON shape.
        self.assertIn('抱着慢慢走慢慢走',rows[1]['revision_draft'])
        self.assertNotIn('抱着慢慢走慢慢走',rows[1]['body'])
        self.assertIn('未经允许',rows[23]['outline_brief'])

    def test_frozen_files_sha_and_document_partition(self):
        out=ROOT/'data/writing-course-v1/reviewed-v2'
        if not out.exists():self.skipTest('full corpus build not run')
        manifest=json.loads((out/'manifest.json').read_text(encoding='utf8'))
        for name,info in manifest['outputs'].items():
            self.assertEqual(hashlib.sha256((out/name).read_bytes()).hexdigest(),info['sha256'],name)
        rows=writing.load_rows(out/'candidate-all.jsonl')
        self.assertEqual(len(rows),98)
        self.assertEqual(len({r['document_id'] for r in rows}),74)
        documents={}
        groups={}
        for row in rows:
            for index in (documents,groups):
                key=row['document_id'] if index is documents else row['similarity_group']
                self.assertEqual(index.setdefault(key,row['split']),row['split'])
            self.assertLessEqual(row['encoded_character_tokens'],2048)
            self.assertNotIn('【',row['messages'][0]['content'])
        train=writing.load_rows(out/'train.jsonl')
        self.assertEqual(len({(r['grade'],r['genre']) for r in train}),36)
        blocked={d['document_id'] for d in writing.load_rows(out/'quarantine.jsonl')}
        self.assertFalse(blocked & set(documents))

    def test_bnu_editorial_changes_replay_exactly_and_keep_raw(self):
        src=ROOT/'data/writing-course-v1-sources'
        raw=writing.load_rows(src/'bnu.raw.jsonl')
        self.assertEqual(len(raw),8119)
        reviews=writing.load_rows(src/'bnu-reviews.jsonl')
        self.assertEqual(sum(r['status']=='student_edited_reviewed' for r in reviews),2)
        for review in reviews:
            original=raw[review['source_index']]['content']
            self.assertEqual(writing.sha(original),review['source_body_sha256'])
            if 'corrected_body' not in review:continue
            body=writing.clean_content(original)[0]
            for edit in review['editorial_edits']:
                self.assertEqual(body.count(edit['before']),edit['occurrences'])
                body=body.replace(edit['before'],edit['after'])
            self.assertEqual(body,review['corrected_body'])


if __name__=='__main__': unittest.main()
