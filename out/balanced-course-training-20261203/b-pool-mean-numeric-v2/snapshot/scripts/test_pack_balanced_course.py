import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import pack_balanced_course as p
from train_comprehensive_course import BASE_QUOTAS, encode_dialog, persona_prefix, parameter_count


class PackageTests(unittest.TestCase):
    def test_frozen_package_does_not_approve_training_and_counts_real_go_codec(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            persona = dict(name='学习伙伴', city='小城', grade='三年级', father='爸爸')
            (base/'persona.json').write_text(json.dumps(persona, ensure_ascii=False), encoding='utf-8')
            (base/'vocab.json').write_text(json.dumps('问答：\n'), encoding='utf-8')
            student_cfg=dict(dim=2,layers=1,heads=1,context=1024,vocab_size=6,gelu=True)
            (base/'student_init.json').write_text(json.dumps(dict(config=student_cfg,vocabulary='问答：\n',weights=[0.]*parameter_count(student_cfg))),encoding='utf-8')
            cfg = dict(pools={}, context=2048, replay_ratio=.4)
            for field in ['persona', 'vocab']:
                path = base/(field+'.json')
                cfg[field] = dict(path=str(path), sha256=p.sha(path))
            cfg['student_init']=dict(path=str(base/'student_init.json'),sha256=p.sha(base/'student_init.json'))
            for pool, quota in BASE_QUOTAS.items():
                path = base/(pool+'.jsonl')
                rows = []
                for i in range(quota):
                    rows.append(dict(id=f'{pool}-{i}', source_document_id=f'doc-{pool}-{i}', fact_id=f'fact-{pool}-{i}',
                                     messages=[dict(role='user', content=f'【对话】{pool}{i}第一问'), dict(role='assistant', content='第一答'),
                                               dict(role='user', content='再说一遍'), dict(role='assistant', content='第一答')]))
                path.write_text(''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in rows), encoding='utf-8')
                cfg['pools'][pool] = [dict(path=str(path), sha256=p.sha(path))]
            ip = base/'inputs.json'
            ip.write_text(json.dumps(cfg), encoding='utf-8')
            out = base/'packed'
            result = subprocess.run([sys.executable, p.__file__, '--inputs', str(ip), '--out', str(out), '--steps', '1'], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads((out/'manifest.candidate.json').read_text(encoding='utf-8'))
            self.assertIs(manifest['gates_passed'], False)
            self.assertFalse(manifest['semantic_budget_sufficient'])
            self.assertEqual(manifest['student_budget']['student_config']['vocab_size'],len(json.loads((out/'vocabulary.json').read_text(encoding='utf-8')))+2)
            self.assertEqual(manifest['plan']['feasible_steps'], [1, 2])
            vocab = json.loads((out/'vocabulary.json').read_text(encoding='utf-8'))
            encoder = {c:i+2 for i,c in enumerate(vocab)}
            row = json.loads((out/'dialogue.jsonl').read_text(encoding='utf-8').splitlines()[-1])
            self.assertFalse(row['messages'][0]['content'].startswith('【'))
            ids, mask, _, _ = encode_dialog(row, encoder, persona_prefix(persona))
            self.assertEqual(manifest['pools']['dialogue']['max_input_tokens'], len(ids)-1)
            self.assertEqual(manifest['pools']['dialogue']['supervised_tokens'], sum(mask)*BASE_QUOTAS['dialogue'])
            self.assertEqual(vocab[:4], '问答：\n')
            # Frozen input tampering must fail rather than acquire a new hash silently.
            (base/'math.jsonl').write_text('{}\n', encoding='utf-8')
            failed = subprocess.run([sys.executable, p.__file__, '--inputs', str(ip), '--out', str(base/'tampered')], capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn('frozen source changed', failed.stderr)

    def test_codec_rejects_multiline_and_non_alternating_roles(self):
        for messages in [[dict(role='user', content='x\ny'), dict(role='assistant', content='z')],
                         [dict(role='user', content='x'), dict(role='tool', content='y')]]:
            with self.assertRaises(ValueError):
                p.checked_messages(messages)

    def test_answer_aux_spans_bind_explicit_terminal_annotations_without_guessing(self):
        for answer, target in [('无法确定', '依据：没有连接；答案：无法确定。'), (0, '把0和0合起来，结果是0。')]:
            messages = [dict(role='user', content='自然问题'), dict(role='assistant', content=target)]
            span = p.bind_terminal_answer({'answer':answer}, messages, 'answer')[0]
            self.assertEqual(target[span['start']:span['end']], str(answer))
        for target in ['答案：10。', '答案：0。后来改成1。']:
            with self.assertRaises(ValueError):
                p.bind_terminal_answer({'answer':0}, [dict(role='user',content='问题'),dict(role='assistant',content=target)], 'answer')


if __name__ == '__main__':
    unittest.main()
