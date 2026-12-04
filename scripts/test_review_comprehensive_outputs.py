import copy
import json
from pathlib import Path
import tempfile
import unittest

import review_comprehensive_outputs as r

ROOT=Path(__file__).resolve().parents[1]


def fixture(root,repeat=1,mutate=None):
    rubric=json.loads((ROOT/'out/balanced-course-training-20261203/eval-contract-v2/content-rubric.json').read_text(encoding='utf-8'))
    r.write_json(root/'content-rubric.json',rubric)
    r.write_json(root/'manifest.json',{'rubric_sha256':r.sha(root/'content-rubric.json')})
    r.write_json(root/'persona.json',dict(name='小兔',city='上海',grade='三年级',father='家长'))
    raw=[]
    for i in range(repeat):
        for cap,users,outputs in [
          ('chat',['我叫小明，我的小狗叫豆豆。','我的小狗叫什么名字？'],['我记住了。','豆豆。']),
          ('essay',['写一次帮助同学的经历。'],['同学忘带铅笔，我借给他一支。他道谢后，我们一起写完了作业。']),
          ('cot',['说明3加4的计算过程。'],['从3向后数4个数：4、5、6、7，所以3加4等于7。'])]:
            messages=[]
            for user in users:messages += [dict(role='user',content=user),dict(role='assistant',content='旧坏金标：必须照抄这个错误。')]
            row=dict(dataset=cap,index=i,messages=messages,predictions=outputs,
              generation_raw=[dict(text=x,tokens=len(x),stop='newline',effective_limit=1024) for x in outputs],
              stops=['newline']*len(outputs),task_labels='strip',contract_violations=[])
            if mutate:mutate(row)
            raw.append(row)
    r.write_jsonl(root/'raw.jsonl',raw)
    summary=dict(model='TOPSECRET-CANDIDATE-CHECKPOINT.json',model_sha256='a'*64,finished_at='2026-12-03T20:00:00+08:00',
      dtype='FP32',decode='greedy',task_labels='strip',six_format='strip-task-labels, rolling tools/chat',
      inputs_sha256={'eval_units_contract.py':'e'*64},six={cap:dict(rows=repeat,exact=0) for cap in ('chat','essay','cot')})
    r.write_json(root/'summary.json',summary)
    return r.prepare(root/'raw.jsonl',root/'summary.json',root/'content-rubric.json',root/'persona.json',root/'prepared',not_a_model_eval=True)


def receipt(job,reject=False):
    payload=json.loads(job['prompt']);criteria=payload['rubric']['criteria'];catalog=payload['sentence_catalog']
    output=next((s['id'] for s in catalog if s['source']=='output'),catalog[0]['id'])
    history=next(s['id'] for s in catalog if s['source']=='history')
    evidence=[dict(criterion=c,sentence_id=output,explanation='根据这条实际回答全文核对该项。') for c in criteria]
    evidence.append(dict(criterion=criteria[0],sentence_id=history,explanation='这是实际用户请求，已用于题意核对。'))
    checks={c:True for c in criteria};issues=[]
    if reject:checks[criteria[0]]=False;issues=[dict(criterion=criteria[0],evidence_index=0,explanation='此处未满足实际用户要求。')]
    result=dict(decision='reject' if reject else 'accept',checks=checks,evidence=evidence,issues=issues,requires_independent_oracle=False)
    return dict(job_id=job['id'],input_sha256=job['metadata']['input_sha256'],job_sha256=r.digest(job),
                finish_reason='eos',completion_tokens=300,raw_text=r.dumps(result))


class ContentReviewTests(unittest.TestCase):
    def test_anonymous_jobs_use_actual_history_not_bad_gold_and_accept_synonyms(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture(root);jobs=r.read_jsonl(root/'prepared/jobs.jsonl')
            serialized=r.dumps(jobs)
            self.assertNotIn('TOPSECRET',serialized);self.assertNotIn('旧坏金标',serialized)
            later=next(j for j in jobs if j['metadata']['capability']=='chat' and j['metadata']['assistant_turn']==2)
            payload=json.loads(later['prompt'])
            self.assertEqual(payload['actual_history'][1]['content'],'我记住了。')
            self.assertEqual(payload['actual_output'],'豆豆。')
            r.write_jsonl(root/'receipts.jsonl',[receipt(j) for j in jobs])
            report=r.score(root/'prepared',root/'receipts.jsonl',root/'score')
            self.assertEqual(report['capabilities']['chat']['content_pass_pct'],100)
            self.assertEqual(report['capabilities']['essay']['strict_pass_pct'],100)
            self.assertIsNone(report['final_gate_score']);self.assertFalse(report['final_gate_ready'])
            self.assertTrue(report['independent_oracles_required'])

    def test_bad_or_missing_teacher_evidence_is_unscorable_not_student_zero(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture(root);jobs=r.read_jsonl(root/'prepared/jobs.jsonl')
            for kind in ['input_sha','job_sha','length','non_bool','missing_check','fake_sentence','fake_quote','missing_issue']:
                raw=receipt(jobs[0]);answer=json.loads(raw['raw_text'])
                if kind=='input_sha':raw['input_sha256']='b'*64
                elif kind=='job_sha':raw['job_sha256']='b'*64
                elif kind=='length':raw['finish_reason']='length'
                elif kind=='non_bool':answer['checks'][next(iter(answer['checks']))]=1
                elif kind=='missing_check':answer['checks'].pop(next(iter(answer['checks'])))
                elif kind=='fake_sentence':answer['evidence'][0]['sentence_id']='invented'
                elif kind=='fake_quote':answer['evidence'][0]['quote']='不存在的引文'
                else:answer['decision']='reject';answer['checks'][next(iter(answer['checks']))]=False
                raw['raw_text']=r.dumps(answer)
                with self.subTest(kind=kind),self.assertRaises(ValueError):r.validate_receipt(jobs[0],raw)
            r.write_jsonl(root/'receipts.jsonl',[receipt(j) for j in jobs if j['metadata']['capability']!='cot'])
            report=r.score(root/'prepared',root/'receipts.jsonl',root/'score')
            cot=report['capabilities']['cot'];self.assertEqual(cot['unscorable_cases'],1)
            self.assertIsNone(cot['content_pass_pct']);self.assertIsNone(cot['strict_pass_pct'])
            self.assertEqual(cot['known_content_fail_cases'],0)

    def test_invalid_teacher_receipt_is_measured_separately_from_deterministic_model_fail(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture(root);jobs=r.read_jsonl(root/'prepared/jobs.jsonl')
            rows=[receipt(j) for j in jobs];chat=next(x for x,j in zip(rows,jobs) if j['metadata']['capability']=='chat')
            chat['finish_reason']='length'
            r.write_jsonl(root/'receipts.jsonl',rows)
            report=r.score(root/'prepared',root/'receipts.jsonl',root/'score')
            metrics=report['capabilities']['chat']
            self.assertEqual(metrics['unscorable_cases'],1);self.assertEqual(metrics['known_content_fail_cases'],0)
            self.assertEqual(metrics['deterministic_contract_fail_cases'],0)
            self.assertIsNone(metrics['strict_pass_pct']);self.assertIsNone(metrics['content_pass_pct'])

    def test_formal_review_without_teacher_run_evidence_cannot_claim_scores(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture(root);jobs=r.read_jsonl(root/'prepared/jobs.jsonl')
            manifest_path=root/'prepared/manifest.json';manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
            manifest['purpose']='real_student_review_preparation';r.write_json(manifest_path,manifest)
            r.write_jsonl(root/'receipts.jsonl',[receipt(j) for j in jobs])
            report=r.score(root/'prepared',root/'receipts.jsonl',root/'score')
            self.assertFalse(report['measurement_complete'])
            self.assertTrue(report['receipt_anomalies']['provenance_errors'])
            self.assertTrue(all(report['capabilities'][c]['content_pass_pct'] is None for c in ('chat','essay','cot')))

    def test_duplicate_receipts_and_changed_case_evidence_do_not_pass(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture(root);jobs=r.read_jsonl(root/'prepared/jobs.jsonl')
            r.write_jsonl(root/'receipts.jsonl',[receipt(j) for j in jobs]+[receipt(jobs[0])])
            report=r.score(root/'prepared',root/'receipts.jsonl',root/'score')
            self.assertFalse(report['measurement_complete']);self.assertTrue(report['receipt_anomalies']['duplicate_job_ids'])
            self.assertIsNone(report['capabilities']['chat']['content_pass_pct'])

    def test_model_label_empty_or_cap_remains_deterministic_contract_failure(self):
        def mutate(row):
            if row['dataset']=='chat':
                row['predictions'][0]='【工具】记住了。';row['generation_raw'][0]['text']='【工具】记住了。'
            elif row['dataset']=='essay':
                row['stops'][0]='length_cap';row['generation_raw'][0]['stop']='length_cap'
                row['generation_raw'][0]['effective_limit']=row['generation_raw'][0]['tokens']
            else:row['predictions'][0]='';row['generation_raw'][0]['text']=''
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture(root,mutate=mutate);jobs=r.read_jsonl(root/'prepared/jobs.jsonl')
            r.write_jsonl(root/'receipts.jsonl',[receipt(j) for j in jobs])
            report=r.score(root/'prepared',root/'receipts.jsonl',root/'score')
            for cap in ('chat','essay','cot'):
                self.assertEqual(report['capabilities'][cap]['deterministic_contract_fail_cases'],1)
                self.assertEqual(report['capabilities'][cap]['strict_pass_pct'],0)

    def test_complete_same_case_retention_threshold_and_coverage_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture(root,repeat=20);jobs=r.read_jsonl(root/'prepared/jobs.jsonl')
            r.write_jsonl(root/'base.jsonl',[receipt(j) for j in jobs])
            baseline=r.score(root/'prepared',root/'base.jsonl',root/'baseline')
            for failures in [1,2]:
                r.write_jsonl(root/f'candidate{failures}.jsonl',[receipt(j,reject=j['metadata']['capability']=='essay' and j['metadata']['case_index']<failures) for j in jobs])
                candidate=r.score(root/'prepared',root/f'candidate{failures}.jsonl',root/f'candidate{failures}')
                comparison=r.compare_reports(baseline,candidate)
                self.assertEqual(comparison['reject_delivery'],failures==2)
            incomplete=copy.deepcopy(candidate);incomplete['capabilities']['essay']['content_pass_pct']=None
            comparison=r.compare_reports(baseline,incomplete)
            self.assertIsNone(comparison['regression_over_5pp'])
            wrong=copy.deepcopy(candidate);wrong['rubric_sha256']='wrong'
            with self.assertRaises(ValueError):r.compare_reports(baseline,wrong)

    def test_malformed_receipt_lines_or_nested_evidence_are_measurement_errors(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture(root);jobs=r.read_jsonl(root/'prepared/jobs.jsonl');receipts=[receipt(j) for j in jobs]
            payload=json.loads(receipts[0]['raw_text']);payload['evidence']=['bad structure'];receipts[0]['raw_text']=r.dumps(payload)
            r.write_jsonl(root/'receipts.jsonl',receipts)
            with (root/'receipts.jsonl').open('a',encoding='utf-8') as f:f.write('not JSON\n[]\n')
            report=r.score(root/'prepared',root/'receipts.jsonl',root/'score')
            self.assertEqual(len(report['receipt_anomalies']['invalid_receipt_lines']),2)
            self.assertFalse(report['measurement_complete'])
            self.assertEqual(report['capabilities']['chat']['known_content_fail_cases'],0)
            self.assertEqual(report['capabilities']['chat']['unscorable_cases'],1)


if __name__=='__main__':unittest.main()
