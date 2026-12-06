import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from audit_repair_course import run
from course_row_contract import canonical,sha
from test_course_quality_rules import row,pair


class Export(unittest.TestCase):
    def fixture(self,root,rows):
        source=root/'input';source.mkdir();path=source/'dialogue.new.jsonl'
        path.write_text(''.join(canonical(r)+'\n' for r in rows),encoding='utf-8')
        (source/'manifest.json').write_text(json.dumps({'schema':'tinygpt-course-row-v1','files':{path.name:{'sha256':sha(path),'rows':len(rows)}}}),encoding='utf-8')
        return source
    def test_parent_quarantine_dedup_and_original_unchanged(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);bad=row('dialogue',pair('它哈气不理我。','看来它很开心。'))
            sibling=row('dialogue',pair('你好','你好呀'),id='sibling')
            good=row('dialogue',pair('早上好','早上好！'),id='good',source_document_id='good-parent')
            duplicate=copy.deepcopy(good);duplicate['id']='duplicate'
            source=self.fixture(root,[bad,sibling,good,duplicate]);original=sha(source/'dialogue.new.jsonl')
            with contextlib.redirect_stdout(io.StringIO()):report=run(source,root/'output')
            self.assertEqual((report['exported_rows'],report['quarantined_rows'],report['exact_duplicate_rows_removed']),(1,2,1))
            self.assertEqual(sha(source/'dialogue.new.jsonl'),original)
            with self.assertRaises(FileExistsError):run(source,root/'output')
            records=[json.loads(x) for x in (root/'output/quarantine.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual(records[1]['reason'],'same_parent_as_flagged_row')
            self.assertIn('它哈气',json.loads((root/'output/issues.jsonl').read_text(encoding='utf-8'))['original']['messages'][0]['content'])
    def test_source_drift_refused(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);source=self.fixture(root,[row('dialogue',pair('你好','你好'))])
            with (source/'dialogue.new.jsonl').open('a',encoding='utf-8') as f:f.write(' ') 
            with self.assertRaisesRegex(ValueError,'SHA mismatch'):run(source,root/'output')

if __name__=='__main__':unittest.main(verbosity=2)
