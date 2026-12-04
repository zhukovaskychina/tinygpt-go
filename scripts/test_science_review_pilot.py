import copy
import json
from pathlib import Path
import tempfile
import unittest

import prepare_science_review_pilot as s
from prompt_contract import assert_no_task_markers

ROOT=Path(__file__).resolve().parents[1]
PILOT=ROOT/'data/science-review-pilot-v1'


class SciencePilotTests(unittest.TestCase):
    def test_actual_source_and_all_frozen_rows_reproduce_input_audit(self):
        manifest=json.loads((PILOT/'manifest.json').read_text(encoding='utf-8'))
        rows=s.read_jsonl(ROOT/'data/knowledge-course-v4/train.jsonl');audits=s.read_jsonl(PILOT/'source-input-audit.jsonl')
        self.assertEqual(len(rows),5445);self.assertEqual(s.sha(ROOT/'data/knowledge-course-v4/train.jsonl'),manifest['source_sha256'])
        for row,audit in zip(rows,audits):
            self.assertEqual(s.digest(row),audit['source_row_sha256']);self.assertEqual(s.inspect_input(row),audit['audit'])
        quarantine=s.read_jsonl(PILOT/'quarantine.missing-input.jsonl');self.assertEqual(len(quarantine),16)
        self.assertEqual(manifest['literal_external_reference_rows'],0);self.assertEqual(manifest['actual_question_types'],{'判断题':2360,'选择题':3085})
        for name,digest in manifest['files'].items():self.assertEqual(s.sha(PILOT/name),digest)

    def test_teacher_visible_input_is_independent_of_gold_and_explanation(self):
        source=s.read_jsonl(PILOT/'pilot.sources.jsonl')[0];row=source['original_row'];other=copy.deepcopy(row)
        other['gold_index']=(other['gold_index']+1)%len(other['source_options']);other['gold_option_text']=other['source_options'][other['gold_index']]
        other['source_thought_audit_only']='HIDDEN_EXPLANATION_SENTINEL';other['messages']=[dict(role='assistant',content='HIDDEN_BAD_OLD_ANSWER')]
        a=s.make_job(row,'source',1,'a'*64);b=s.make_job(other,'source',1,'a'*64)
        self.assertEqual(a['system'],b['system']);self.assertEqual(a['prompt'],b['prompt']);self.assertNotEqual(a['metadata'],b['metadata'])
        visible=json.loads(a['prompt']);self.assertEqual(set(visible),{'question','options'})
        self.assertEqual(visible['question'],row['source_question']);self.assertEqual([o['text'] for o in visible['options']],row['source_options'])
        self.assertNotIn('HIDDEN',str(b));self.assertNotIn('source_thought_audit_only',b['metadata'])

    def test_missing_numbered_inputs_and_external_images_are_not_teacher_jobs(self):
        row=s.read_jsonl(PILOT/'pilot.sources.jsonl')[0]['original_row'];row=copy.deepcopy(row)
        for question,options in [('如图所示，哪个灯泡会亮？',['甲','乙']),('根据下表判断哪种植物最多？',['杨树','柳树']),('制作生态瓶的正确顺序是？',['①②③','③②①'])]:
            row.update(source_question=question,source_options=options,gold_index=0,gold_option_text=options[0])
            self.assertFalse(s.inspect_input(row)['eligible'])
            with self.assertRaisesRegex(ValueError,'missing-input'):s.make_job(row,'x',1,'a'*64)
        row.update(source_question='我们可以在平面图中记录生物的位置。',source_options=['正确','错误'],gold_index=0,gold_option_text='正确')
        self.assertTrue(s.inspect_input(row)['eligible'])

    def test_pilot_cell_counts_no_duplicates_and_no_quarantine_or_task_markers(self):
        jobs=s.read_jsonl(PILOT/'teacher.jobs.jsonl');self.assertEqual(len(jobs),47);self.assertEqual(len({j['metadata']['source_row_id'] for j in jobs}),47)
        quarantined={r['source_row_id'] for r in s.read_jsonl(PILOT/'quarantine.missing-input.jsonl')}
        self.assertFalse(quarantined&{j['metadata']['source_row_id'] for j in jobs})
        for job in jobs:assert_no_task_markers([dict(content=job['system']),dict(content=job['prompt'])])
        manifest=json.loads((PILOT/'manifest.json').read_text(encoding='utf-8'))
        for key,cell in manifest['grade_subject_coverage'].items():self.assertEqual(cell['pilot_selected'],1 if key=='grade1|地球与宇宙科学' else 2)
        self.assertFalse(manifest['training_ready'])

    def test_comparison_separates_agreement_disagreement_uncertain_measurement_failure(self):
        jobs=s.read_jsonl(PILOT/'teacher.jobs.jsonl')[:6];receipts=[]
        for i,job in enumerate(jobs):
            gold=job['metadata']['source_gold_option_id'];allowed=[x['id'] for x in json.loads(job['prompt'])['options']]
            selected=next(x for x in allowed if x!=gold) if i==1 else gold
            answer=dict(selected_options=[] if i==2 else [selected],reason='fake receipt; not scientific evidence',confidence=.5,uncertain=i==2)
            receipts.append(dict(job_id=job['id'],input_sha256=s.digest(dict(system=job['system'],prompt=job['prompt'])),job_sha256=s.digest(job),raw_text=s.canonical(answer),finish_reason='eos'))
        receipts[3]['input_sha256']='0'*64;receipts[4]['finish_reason']='length';receipts.append(copy.deepcopy(receipts[5]))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);s.write_rows(root/'jobs.jsonl',jobs);s.write_rows(root/'raw.jsonl',receipts)
            report=s.compare(root/'jobs.jsonl',root/'raw.jsonl',root/'result')
            self.assertEqual(report['counts'],{'agreement':1,'disagreement':1,'uncertain':1,'unscorable':3});self.assertIsNone(report['final_semantic_gate'])
            actual=s.read_jsonl(root/'result/comparison.receipts.jsonl');self.assertTrue(all(r['teacher_agreement_is_not_truth'] for r in actual))
            self.assertEqual(actual[0]['question'],json.loads(jobs[0]['prompt'])['question']);self.assertEqual(actual[0]['teacher_raw'],[receipts[0]])

    def test_invalid_teacher_json_is_unscorable_not_a_source_fact_judgment(self):
        good=dict(selected_options=['A'],reason='test reason',confidence=.8,uncertain=False)
        self.assertEqual(s.parse_teacher(s.canonical(good),{'A','B'}),good)
        for changes in [dict(selected_options=['A','B']),dict(selected_options=[]),dict(confidence=True),dict(reason=''),dict(uncertain='false'),dict(selected_options=['Z'])]:
            with self.assertRaises(ValueError):s.parse_teacher(s.canonical(dict(good,**changes)),{'A','B'})
        with self.assertRaises(ValueError):s.parse_teacher('{"selected_options":["A"],"selected_options":["B"]}',{'A','B'})

    def test_full_eligible_queue_preserves_visible_contract_and_excludes_all_opened_inputs(self):
        folder=ROOT/'data/science-independent-reanswer-full-v1';manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
        jobs=s.read_jsonl(folder/'teacher.jobs.jsonl');self.assertEqual(len(jobs),5382)
        original={r['id']:r for r in s.read_jsonl(ROOT/'data/knowledge-course-v4/train.jsonl')}
        opened={j['metadata']['source_row_id'] for j in s.read_jsonl(PILOT/'teacher.jobs.jsonl')}
        incomplete={j['source_row_id'] for j in s.read_jsonl(PILOT/'quarantine.missing-input.jsonl')}
        self.assertFalse({j['metadata']['source_row_id'] for j in jobs}&(opened|incomplete));self.assertEqual(len({j['id'] for j in jobs}),5382)
        for job in jobs:
            meta=job['metadata'];source=original[meta['source_row_id']];visible=json.loads(job['prompt'])
            self.assertEqual(set(visible),{'question','options'});self.assertEqual(visible['question'],source['source_question'])
            self.assertEqual([o['text'] for o in visible['options']],source['source_options']);self.assertEqual(meta['source_row_sha256'],s.digest(source))
            self.assertEqual(meta['source_document_id'],source['document_id']);self.assertEqual(meta['grade'],source['grade'])
            self.assertEqual(job['system'],s.SYSTEM);self.assertEqual((job['temperature'],job['max_new_tokens']),(0,512));self.assertNotIn('source_thought_audit_only',meta)
            assert_no_task_markers([dict(content=job['system']),dict(content=job['prompt'])])
        self.assertFalse(manifest['semantic_acceptance']);self.assertFalse(manifest['training_ready'])
        for name,expected in manifest['files'].items():self.assertEqual(s.sha(folder/name),expected)

    def test_full_queue_refuses_opened_pilot_with_changed_source_mapping(self):
        source=s.read_jsonl(PILOT/'pilot.sources.jsonl')[0]['original_row']
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);s.write_rows(root/'source.jsonl',[source]);job=s.make_job(source,root/'source.jsonl',1,s.sha(root/'source.jsonl'));job['metadata']['source_row_sha256']='0'*64
            s.write_rows(root/'pilot.jsonl',[job])
            with self.assertRaisesRegex(ValueError,'frozen source'):s.prepare_eligible(root/'source.jsonl',root/'pilot.jsonl',root/'out')


if __name__=='__main__':unittest.main()
