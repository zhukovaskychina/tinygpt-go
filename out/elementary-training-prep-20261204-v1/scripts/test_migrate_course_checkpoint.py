import importlib.util
import unittest
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import migrate_course_checkpoint as m


class MigrationTests(unittest.TestCase):
    def test_missing_source_records_failed_start_and_never_exports_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'experiment/new.json'
            args=['migration','--init',str(Path(tmp)/'missing.json'),'--vocab',str(Path(tmp)/'vocab.txt'),'--out',str(out)]
            with patch.object(sys,'argv',args):
                with self.assertRaises(FileNotFoundError):m.main()
            meta=json.loads(Path(str(out)+'.meta.json').read_text(encoding='utf-8'))
            self.assertEqual(meta['status'],'failed');self.assertIn('started_at',meta);self.assertIn('stopped_at',meta)
            self.assertFalse(out.exists())

    def fixture(self):
        cfg=dict(dim=2,layers=1,heads=1,context=3,vocab_size=4,gelu=True)
        n=m.parameter_count(cfg)
        return dict(version=4,config=cfg,vocabulary='甲乙',weights=[i/1000 for i in range(n)])

    def test_layout_preserves_all_original_floats_and_head_stride(self):
        old=self.fixture(); new,proof=m.migrate_payload(old,'乙丙甲丁',5,42)
        self.assertEqual(new['vocabulary'],'甲乙丙丁')
        self.assertEqual(new['version'],4)
        self.assertEqual(len(new['weights']),m.parameter_count(new['config']))
        self.assertTrue(proof['all_old_values_exact'])
        o=m.split_flat(old); n=m.split_flat(new)
        self.assertEqual(o['token'],n['token'][:8])
        self.assertEqual(o['position'],n['position'][:6])
        self.assertEqual(o['body'],n['body'])
        for i in range(2): self.assertEqual(o['head'][i*4:(i+1)*4],n['head'][i*6:i*6+4])
        self.assertEqual(new,m.migrate_payload(old,'乙丙甲丁',5,42)[0])
        with self.assertRaises(ValueError):m.migrate_payload(old,'丙',2,42)

    @unittest.skipUnless(importlib.util.find_spec('torch'),'torch not installed')
    def test_real_torch_old_logits_and_go_flat_roundtrip(self):
        old=self.fixture(); new,_=m.migrate_payload(old,'丙丁',5,42)
        proof=m.verify_torch(old,new)
        self.assertLessEqual(proof['max_old_logit_abs_error'],1e-6)
        self.assertTrue(proof['flat_roundtrip_fp32_equal'])


if __name__=='__main__':unittest.main()
