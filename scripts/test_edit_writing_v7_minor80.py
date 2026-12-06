"""Provenance and bounded-edit integrity tests, not semantic quality tests."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import edit_writing_v7_minor80 as e


class MinorEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources={x['document_id']:x for x in map(json.loads,e.SOURCE.read_text(encoding='utf8').splitlines())}
        cls.reviews=list(map(json.loads,e.REVIEWS.read_text(encoding='utf8').splitlines()))

    def test_raw_span_replay_preserves_unedited_bytes(self):
        body,raw='甲乙丙乙丁','甲\n\n乙丙\n乙丁'
        actual,newraw,trace=e.replace_traced(body,raw,'乙','新','explicit')
        self.assertEqual(actual,'甲新丙新丁')
        replay=raw
        for x in reversed(trace['occurrences']):
            self.assertEqual(raw[x['raw_start']:x['raw_end']],x['raw_before'])
            replay=replay[:x['raw_start']]+x['raw_after']+replay[x['raw_end']:]
        self.assertEqual(replay,newraw)
        self.assertEqual(newraw,'甲\n\n新丙\n新丁')

    def test_literal_mismatch_fails_instead_of_silent_edit(self):
        with self.assertRaises(ValueError):e.replace_traced('甲乙','甲乙','不存在','丙','reason')

    def test_actual_80_dispositions_and_no_title_overstripping(self):
        minor=[r for r in self.reviews if r['decision']=='minor_edit']
        self.assertEqual(len(minor),80)
        results=[e.apply_edits(self.sources[r['document_id']])[0] for r in minor]
        self.assertEqual(sum(x is not None for x in results),79)
        for n in (194,195,196):
            d=self.sources[f'body-v7-plain-{n:04}'];new,_=e.apply_edits(d)
            self.assertTrue(new['body'].startswith(d['title']))
        d=self.sources['body-v7-plain-0199'];new,ops=e.apply_edits(d)
        self.assertTrue(new['body'].startswith('画桌上的橡皮，方方正正'))
        self.assertEqual(ops[0]['occurrence_count'],1)

    def test_every_operation_replays_full_source_and_hash(self):
        for review in self.reviews:
            if review['decision']!='minor_edit':continue
            source=self.sources[review['document_id']];new,ops=e.apply_edits(source)
            if new is None:continue
            body,raw,title=source['body'],source['body_raw'],source['title']
            for op in ops:
                if op['kind']=='explicit_title_change':
                    self.assertEqual(title,op['before']);title=op['after'];continue
                self.assertEqual(e.sha(body),op['before_body_sha256'])
                self.assertEqual(e.sha(raw),op['before_raw_sha256'])
                for span in reversed(op['occurrences']):
                    a,b=span['normalized_start'],span['normalized_end']
                    self.assertEqual(body[a:b],span['before'])
                    body=body[:a]+span['after']+body[b:]
                    a,b=span['raw_start'],span['raw_end']
                    self.assertEqual(raw[a:b],span['raw_before'])
                    raw=raw[:a]+span['raw_after']+raw[b:]
                self.assertEqual(e.sha(body),op['after_body_sha256'])
                self.assertEqual(e.sha(raw),op['after_raw_sha256'])
                self.assertEqual(e.single(raw),body)
            self.assertEqual((body,raw,title),(new['body'],new['body_raw'],new['title']))

    def test_all_candidates_pending_and_parent_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'fresh';m=e.build(out)
            self.assertEqual(m['independent_quality_pass_count'],0)
            docs=list(map(json.loads,(out/'bodies.candidate.jsonl').read_text(encoding='utf8').splitlines()))
            self.assertEqual(len(docs),79)
            for d in docs:
                src=self.sources[d['parent_document_id']]
                self.assertEqual(d['grade'],src['grade']);self.assertEqual(d['genre'],src['genre'])
                self.assertEqual(d['original_work_id'],src['source_metadata']['original_work_id'])
                self.assertFalse(d['training_ready']);self.assertFalse(d['body_review_pass'])
                self.assertTrue(d['body_raw_is_editorial_draft_not_teacher_output'])
                self.assertEqual(d['source_body_raw'],src['body_raw'])
                self.assertNotIn('teacher_output_sha256',d)
            with self.assertRaises(FileExistsError):e.build(out)

    def test_source_drift_blocks_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source';source.write_text('drift',encoding='utf8')
            out=Path(tmp)/'never'
            with patch.object(e,'SOURCE',source),self.assertRaises(ValueError):e.build(out)
            self.assertFalse(out.exists())


if __name__=='__main__':unittest.main()
