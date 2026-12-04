"""Freeze/file-selection checks without network, model weights, or CUDA."""
import unittest
import prepare_qwen35_teacher_snapshot as p


class SnapshotSelectionTests(unittest.TestCase):
    def entries(self):
        names=p.REQUIRED|{'model.safetensors-00001-of-00004.safetensors','tokenizer_extra_config.json'}
        return [dict(Path=n,Type='blob',Size=1,Sha256='a'*64,Revision='b'*40) for n in sorted(names)]

    def test_actual_safetensors_naming_and_native_template_are_included(self):
        result=p.select_files(self.entries())
        self.assertIn('model.safetensors-00001-of-00004.safetensors',[x['Path'] for x in result])
        self.assertIn('chat_template.jinja',[x['Path'] for x in result])
        self.assertIn('README.md',[x['Path'] for x in result])
        self.assertIn('tokenizer_extra_config.json',[x['Path'] for x in result])

    def test_missing_template_or_file_sha_refuses_freeze(self):
        with self.assertRaisesRegex(ValueError,'required'):
            p.select_files([x for x in self.entries() if x['Path']!='chat_template.jinja'])
        entries=self.entries();entries[0]['Sha256']=None
        with self.assertRaisesRegex(ValueError,'unpinned'):p.select_files(entries)


if __name__=='__main__':unittest.main()
