import json
from pathlib import Path
import tempfile
import unittest

import prepare_balanced_writing as prep
import curate_balanced_writing as curate


class BalancedWritingTests(unittest.TestCase):
    def test_legacy_numeric_or_wordcount_title_is_not_a_gold_topic(self):
        for title in ('0706','560字','（字）','作文001','无题'):
            self.assertFalse(prep.legacy_title_is_meaningful(title))
        self.assertTrue(prep.legacy_title_is_meaningful('小白兔和小熊'))

    def test_legacy_plain_editor_whole_job_is_faithful_and_metadata_minimized(self):
        source=dict(document_id='legacyplain-1',legacy_id='legacy-1',teacher_title='',teacher_body='小兔把苹果分给朋友。',
                    source_grade='G01',grade_verified_from_source=True,original_title_unknown=True,
                    bnu_raw_row=dict(source='PRIVATE_STUDENT_METADATA_SENTINEL'),bnu_raw_row_sha256='private-row')
        job=prep.legacy_plain_editor_job(source)
        self.assertEqual(job['metadata']['output_format'],'plain_body')
        self.assertIn('只输出正文纯文本',job['system'])
        self.assertNotIn('唯一JSON',job['system'])
        self.assertNotIn('PRIVATE_STUDENT_METADATA_SENTINEL',prep.dumps(job))
        self.assertTrue(job['metadata']['original_title_unknown'])
        self.assertTrue(job['metadata']['query_regenerated_required'])
        prep.validate_teacher_job_contract(job)

    def test_plain_editor_rejection_is_not_an_essay(self):
        self.assertEqual(curate.decode_legacy_plain_editor('拒绝校对：原文结局缺失，需要另编。')['decision'],'reject')
        self.assertEqual(curate.decode_legacy_plain_editor('需要重写：人物关系无法确认。')['decision'],'needs_rewrite')
        value=curate.decode_legacy_plain_editor('小兔把苹果分给朋友。\n大家很高兴。')
        self.assertEqual(value['decision'],'light_edit')
        self.assertEqual(value['paragraphs'],['小兔把苹果分给朋友。','大家很高兴。'])

    def test_derivative_review_binds_actual_content_after_edit(self):
        doc=dict(qa=[dict(question='谁来了？',answer='小猫',quote='小猫来了。')],qa_review_pass=True)
        doc['qa_review_sha256']=prep.sha(prep.dumps(doc['qa']))
        self.assertTrue(curate.derivative_review_bound(doc,'qa'))
        doc['qa'][0]['answer']='小狗'
        self.assertFalse(curate.derivative_review_bound(doc,'qa'))

    def test_whole_plain_job_system_and_user_agree(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);cards=root/'cards.jsonl'
            prep.write_jsonl(cards,[dict(id='card-1',grade=4,genre='写景',title='雨后',content_brief='雨后观察屋檐水滴。',fact_role_constraints='只写同一次雨后。',closure_or_observation_structure='从窗边看完后收束。')])
            out=root/'plan';prep.prepare_plain_body_cards(out,cards,prep.ROOT/'data/balanced-writing-v1/scope-v2/contract.json')
            job=curate.load_rows(out/'jobs.body.jsonl')[0]
            self.assertIn('只输出正文纯文本',job['system'])
            self.assertIn('不输出JSON',job['system'])
            self.assertNotIn('唯一JSON',job['system'])
            self.assertIn('只输出正文纯文本',job['prompt'])
            prep.validate_teacher_job_contract(job)
            job['system']=prep.SYSTEM
            with self.assertRaises(ValueError):prep.validate_teacher_job_contract(job)

    def test_plain_body_is_explicit_and_preserves_raw_paragraphs(self):
        job=dict(metadata=dict(output_format='plain_body',title='雨后'))
        raw='雨停了。\n\n屋檐还在滴水。'
        value=curate.decode_body_payload(job,raw)
        self.assertEqual(value['paragraphs'],['雨停了。','屋檐还在滴水。'])
        self.assertEqual(value['title'],'雨后')
        self.assertEqual(curate.plain_body_format_flags(job,'雨后\n雨停了。'),['unexpected_title_heading'])
        self.assertEqual(curate.plain_body_format_flags(job,raw),[])
        self.assertEqual(curate.single_paragraph(raw),'雨停了。屋檐还在滴水。')
        with self.assertRaises(ValueError):curate.decode_body_payload(job,'{"body":"雨停了。"}')
        with self.assertRaises(ValueError):curate.decode_body_payload(dict(metadata={}),raw)

    def test_selected_scope_counts_fragments_separately_and_keeps_6000_3000(self):
        policy_path=prep.ROOT/'data/balanced-writing-v1/scope-v2/contract.json'
        _,policy_sha=curate.load_scope_policy(policy_path)
        body='窗外下起了雨，玻璃上留下细细的水痕。'
        doc=dict(document_id='scoped-fragment',grade=6,genre='写景',body=body,body_sha256=prep.sha(body),
                 source_kind='synthetic',split='train',similarity_group='one-source',quality_flags=[],
                 external_overlap=False,external_leakage_audit_complete=True,body_review_pass=True,diversity_review_pass=True,
                 artifact_scope='独立描写片段/扩写素材',scope_review=dict(policy_sha256=policy_sha,body_sha256=prep.sha(body),
                 reviewer='AI independent of teacher',independent_of_teacher=True,complete_for_scope=True,age_appropriate=True,
                 original_work_id='source-one',grade_basis='synthetic-target',final_user_prompt='请写一段雨窗描写。'))
        report=curate.scoped_readiness([doc],[],policy_path)
        self.assertEqual(report['independent_train_works'],0)
        self.assertEqual(report['qualified_fragment_sources_not_counted_as_works'],1)
        self.assertEqual(report['independent_work_minimum'],6000)
        self.assertEqual(report['complete_higher_grade_minimum'],3000)
        self.assertFalse(report['writing_data_ready'])

    def test_natural_reported_speech_is_not_go_role_markup(self):
        self.assertNotIn('format_or_meta',curate.quality_flags('小兔问：“你来了吗？”我点头。',1))
        self.assertIn('format_or_meta',curate.quality_flags('问：你来了吗？答：来了。',1))

    def test_body_receipt_cannot_turn_empty_reason_into_semantic_pass(self):
        doc=dict(title='一件小事',body='我把书放回书架。')
        value=dict(decision='accept',actual_genre='记叙',artifact_scope='完整叙事/描写习作',
                   rubric={k:True for k in curate.DRAFT_RUBRIC},issues=[],scope_reason='')
        self.assertEqual(curate.body_receipt_flags(value,doc,['完整叙事/描写习作']),['missing_scope_reason'])
        value['scope_reason']='行动与收尾明确。'
        self.assertEqual(curate.body_receipt_flags(value,doc,['完整叙事/描写习作']),[])
        value['issues']=[dict(key='facts_constraints',quote='不存在原文',reason='错误')]
        self.assertIn('unsupported_issue_quote',curate.body_receipt_flags(value,doc,['完整叙事/描写习作']))

    def test_sentence_ids_preserve_exact_unicode_quotes_and_spans(self):
        body='我问：“你来了？”他点头。窗外很亮。'
        table=curate.sentence_table(body)
        self.assertEqual([x['text'] for x in table],['我问：“你来了？”','他点头。','窗外很亮。'])
        self.assertEqual(''.join(x['text'] for x in table),body)
        self.assertTrue(all(body[x['start']:x['end']]==x['text'] for x in table))

    def test_repair_lineage_cannot_be_counted_as_independent_work(self):
        docs=[dict(document_id='first',body='早晨我在树下看书。'),dict(document_id='repair',original_work_id='first',body='下午的院子很安静，桌上放着一本故事书。我打开书，读到一位老人的旅行经历。')]
        curate.group_documents(docs)
        self.assertEqual(docs[0]['similarity_group'],docs[1]['similarity_group'])
        self.assertEqual(docs[0]['split'],docs[1]['split'])

    def test_v4_grid_has_explicit_application_types_and_paragraph_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'grid';report=prep.prepare_body_grid_revision(out)
            self.assertEqual(report['jobs'],36)
            rows=prep._load_rows(out/'jobs.body.jsonl')
            self.assertEqual(len({(r['metadata']['grade'],r['metadata']['genre']) for r in rows}),36)
            forms=[r['metadata']['application_form'] for r in rows if r['metadata']['genre']=='应用文']
            self.assertEqual(forms,['便条','通知','倡议书','邀请信','活动方案','建议信'])
            self.assertTrue(all(r['metadata']['paragraphs_output'] for r in rows))
    def test_all_six_task_markers_are_blocked_inside_both_roles(self):
        from prompt_contract import TASK_LABELS
        for label in TASK_LABELS:
            self.assertIn('task_marker_anywhere',curate.quality_flags('我先读书，然后看到'+label+'这几个字。',1))
            rows=[dict(messages=[dict(role='user',content='题目中间'+label+'在这里。'),dict(role='assistant',content='回答中间'+label+'在这里。')])]
            self.assertEqual(curate.task_marker_counts(rows)[label],2)
    def test_v2_plans_slots_without_claiming_unwritten_events_are_distinct(self):
        jobs=prep.plan_event_jobs()
        self.assertEqual(len(jobs),900)
        slots=[slot for job in jobs for slot in job['metadata']['slots']]
        self.assertEqual(len({s['id'] for s in slots}),9000)
        from collections import Counter
        self.assertEqual(set(Counter((s['grade'],s['genre']) for s in slots).values()),{250})
        self.assertTrue(all(j['task']=='writing_event_plan' for j in jobs))
        self.assertTrue(all(j['metadata']['concrete_events_verified'] is False for j in jobs))

    def test_v2_actual_event_binding_review_and_materialization(self):
        job=prep.plan_event_jobs()[0]; slots=job['metadata']['slots']; events=[]
        cases=[dict(participants='我和妈妈照顾同一盆花',object_feature='盆底有排水小孔',goal='判断是否需要浇水',obstacle='表面泥土已经发白',
                    evidence='拨开表层后里面仍湿润',action='暂时放下水壶并记录',turn='表面颜色不能代表整盆干湿',outcome='当天没有再次浇水',
                    originality_note='核心是表层与内部证据不同',cause_kind='观察条件',decision_kind='重新观察',outcome_kind='改变计划'),
               dict(participants='我和弟弟一起摆放花盆',object_feature='嫩茎会逐渐朝亮处偏斜',goal='弄清嫩茎为什么偏向窗边',obstacle='弟弟以为是昨晚碰歪的',
                    evidence='连续记录发现新叶也朝亮处',action='改变花盆摆放方向后再记录',turn='过几天新生部分改变朝向',outcome='排除了只被碰歪的解释',
                    originality_note='核心是多日方向记录与对照',cause_kind='环境变化',decision_kind='小范围试验',outcome_kind='发现误解')]
        for slot,case in zip(slots,cases):events.append(dict(case,id=slot['id']))
        raw=dict(events=events,rejected=[dict(id=s['id'],reason='测试中不生成这些槽位') for s in slots[2:]])
        output=dict(job_id=job['id'],input_sha256=prep.input_sha(job),job_sha256=prep.job_sha(job),finish_reason='eos',raw_text=json.dumps(raw,ensure_ascii=False))
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);prep.write_jsonl(p/'jobs.jsonl',[job]);prep.write_jsonl(p/'outputs.jsonl',[output]);(p/'forbidden.json').write_text('[]')
            report=prep.parse_event_plans(p/'jobs.jsonl',p/'outputs.jsonl',p/'parsed',p/'forbidden.json')
            self.assertEqual(report['concrete_event_candidates'],2)
            reviews=prep._load_rows(p/'parsed/jobs.event-review.jsonl');self.assertEqual(len(reviews),1)
            rj=reviews[0];value=dict(accepted_ids=[e['id'] for e in events],rejected=[],duplicate_pairs=[],notes='两篇具体因果和结果不同。')
            result=dict(job_id=rj['id'],input_sha256=prep.input_sha(rj),job_sha256=prep.job_sha(rj),finish_reason='eos',raw_text=json.dumps(value,ensure_ascii=False))
            prep.write_jsonl(p/'reviews.jsonl',[result])
            report=prep.materialize_event_essays(p/'parsed/events.candidate.jsonl',p/'parsed/jobs.event-review.jsonl',p/'reviews.jsonl',p/'essays')
            self.assertEqual(report['essay_jobs'],2)
            essay=prep._load_rows(p/'essays/jobs.new.jsonl')[0]
            self.assertIn('obstacle',essay['metadata']['event']);self.assertIn('outcome',essay['metadata']['event'])
            self.assertTrue(essay['metadata']['event_neighbor_review_pass'])
            self.assertFalse(report['training_ready'])
            self.assertEqual(len(report['cells_below_planned_250']),36)
            value['duplicate_pairs']=[dict(ids=[e['id'] for e in events],reason='测试明确将两篇并组。')]
            result['raw_text']=json.dumps(value,ensure_ascii=False);prep.write_jsonl(p/'merged-reviews.jsonl',[result])
            merged=prep.materialize_event_essays(p/'parsed/events.candidate.jsonl',p/'parsed/jobs.event-review.jsonl',p/'merged-reviews.jsonl',p/'merged')
            self.assertEqual(merged['essay_jobs'],1)


    def fixture(self):
        job=prep.plan_new(1,[])[0]
        body=('清晨，我拿着小水壶走到阳台。花盆里的泥土有点干，我沿着盆边慢慢浇水。'
              '水从盆底的小孔流出来，我就停住了。妈妈提醒我把地上的水擦干。'
              '我收好水壶，又扶正一片卷起来的叶子。阳光照在叶子上，我等着它慢慢长大。')
        value=dict(title='照顾花盆',body=body[:body.index('妈妈')]+'\n'+body[body.index('妈妈'):],
                   grade=1,genre=job['metadata']['genre'],outline=['发现泥土干','浇水后擦地','收好水壶观察叶子'],
                   material_brief='我发现花盆泥土干，拿小水壶浇水，看到盆底流出水就停下来。妈妈提醒我擦干地上的水，最后我收好了水壶。',
                   qa=[dict(question='我拿什么浇水？',answer='小水壶',quote='我拿着小水壶走到阳台。'),
                       dict(question='水从哪里流出来？',answer='盆底的小孔',quote='水从盆底的小孔流出来，我就停住了。'),
                       dict(question='妈妈提醒我做什么？',answer='擦干地上的水。',quote='妈妈提醒我把地上的水擦干。')],
                   edits=[],reject_reason='')
        output=dict(job_id=job['id'],input_sha256=prep.input_sha(job),job_sha256=prep.job_sha(job),
                    raw_text=json.dumps(value,ensure_ascii=False),finish_reason='eos')
        return job,value,output

    def test_planner_covers_cells_without_relabeling_derivatives(self):
        jobs = prep.plan_new(250, [])
        self.assertEqual(len(jobs), 9000)
        self.assertEqual(len({j['id'] for j in jobs}), 9000)
        self.assertEqual(len({j['prompt'] for j in jobs}), 9000)
        self.assertTrue(all(j['metadata']['stage'] == 'candidate' for j in jobs))
        self.assertTrue(all('【' not in j['prompt'] for j in jobs))

    def test_output_binding_quotes_and_truncation_are_fail_closed(self):
        job = prep.plan_new(1, [])[0]
        body = '早上，我给花盆浇水。泥土湿了，我把小水壶放回原处。' * 3
        payload = dict(title='浇水', body=body, grade=1, genre=job['metadata']['genre'],
                       outline=['发现泥土干', '慢慢浇水', '收好水壶'], material_brief='我给花盆浇水，然后收好水壶。',
                       qa=[dict(question=str(i), answer='小水壶', quote='我把小水壶放回原处。') for i in range(3)], edits=[], reject_reason='')
        output = dict(job_id=job['id'], input_sha256=prep.input_sha(job), job_sha256=prep.job_sha(job),raw_text=json.dumps(payload, ensure_ascii=False), finish_reason='length')
        self.assertIn('truncated_output', curate.parse_output(job, output, [])[1])
        output['finish_reason']='stop'
        output['input_sha256']='wrong'
        self.assertIn('input_sha_mismatch', curate.parse_output(job, output, [])[1])
        output['input_sha256']=prep.input_sha(job)
        output['raw_text']=json.dumps(dict(payload, qa=[dict(question='谁',answer='花',quote='原文不存在')]*3),ensure_ascii=False)
        self.assertIn('unsupported_quote', curate.parse_output(job, output, [])[1])

    def test_similarity_prefix_and_derivative_splits(self):
        body='清晨我推开窗，看见院子里的桂花落了一地。我拿来小扫帚，把花瓣轻轻扫到树根旁。奶奶递给我一个纸袋，我挑出干净的花瓣放进去，准备做一个闻香袋。'
        docs=[dict(document_id='a',body=body),dict(document_id='b',body='啊'+body)]
        curate.group_documents(docs)
        self.assertEqual(docs[0]['similarity_group'],docs[1]['similarity_group'])
        self.assertEqual(docs[0]['split'],docs[1]['split'])

    def test_freeze_refuses_existing_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(FileExistsError):
                prep.prepare(Path(temp), Path('missing'), Path('missing'), 1)

    def test_review_not_replaced_by_length_proxy(self):
        doc=dict(document_id='a', grade=1, genre='记叙', body='我做完了。', title='做事', outline=['开始','经过','结束'],
                 material_brief='我做一件事。',qa=[],quality_flags=[],source_kind='synthetic',split='train',similarity_group='a')
        self.assertFalse(curate.accept_review(doc, {'accept':True}))
        self.assertFalse(curate.readiness([doc], independent=[] )['training_ready'])

    def test_valid_output_retains_raw_and_requires_both_hashes(self):
        job,value,output=self.fixture()
        doc,flags=curate.parse_output(job,output,[])
        self.assertEqual(flags,[])
        self.assertIn('\n',doc['body_raw'])
        self.assertNotIn('\n',doc['body'])
        output['job_sha256']='different'
        self.assertIn('job_sha_mismatch',curate.parse_output(job,output,[])[1])

    def test_external_eval_near_copy_quarantined(self):
        body='春天到了，我走到河边，柳树伸出了细细的枝条。水面映着白云，小船从桥洞下慢慢驶来。我在长椅旁看见刚开的小花。'
        docs=[dict(document_id='new',body=body)]
        curate.group_documents(docs,[dict(document_id='eval',body='啊'+body)])
        self.assertEqual(docs[0]['split'],'quarantine-eval-overlap')

    def test_review_and_derivatives_keep_one_source_and_finite_exposure(self):
        job,value,output=self.fixture(); doc,flags=curate.parse_output(job,output,[])
        review=dict(accept=True,rubric={k:True for k in curate.RUBRIC},issues=[],
                    qa_checks=[dict(index=i,supported=True,reason='原文逐字支持该事实。') for i in range(3)],
                    fact_checks=[dict(claim='浇水',result='正确',reason='盆底排水孔可排出多余的水。')],originality_note='阳台浇水到擦干地面的完整小事件。')
        self.assertTrue(curate.accept_review(doc,review))
        doc.update(split='train',similarity_group='group-a')
        rows,readings=curate.derivative_rows(doc)
        self.assertEqual(len(rows),4);self.assertEqual(len(readings),3)
        self.assertEqual({r['document_id'] for r in rows+readings},{doc['document_id']})
        self.assertEqual({r['split'] for r in rows+readings},{'train'})
        self.assertIn('连续重复',rows[3]['messages'][0]['content'])
        self.assertEqual(rows[3]['messages'][1]['content'],doc['body'])
        review['qa_checks'][0]['supported']=False
        self.assertFalse(curate.accept_review(doc,review))

    def test_parse_finalize_real_files_not_ready_without_audits(self):
        job,value,output=self.fixture()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            prep.write_jsonl(root/'jobs.jsonl',[job]);prep.write_jsonl(root/'outputs.jsonl',[output])
            (root/'forbidden.json').write_text('[]',encoding='utf-8')
            report=curate.parse_stage(root/'jobs.jsonl',root/'outputs.jsonl',root/'parsed',root/'forbidden.json')
            self.assertEqual(report['review_jobs'],1)
            prep.write_jsonl(root/'reviews.jsonl',[])
            final=curate.finalize_stage(root/'parsed/documents.candidate.jsonl',root/'parsed/jobs.review.jsonl',root/'reviews.jsonl',root/'final')
            self.assertFalse(final['training_ready'])
            self.assertEqual((root/'final/writing.candidate.jsonl').read_text(encoding='utf-8'),'')
            with self.assertRaises(FileExistsError):
                curate.parse_stage(root/'jobs.jsonl',root/'outputs.jsonl',root/'parsed',root/'forbidden.json')

    def test_diversity_merges_semantic_variants_and_requires_all_ids(self):
        job,value,output=self.fixture(); first,_=curate.parse_output(job,output,[])
        second=dict(first,document_id='another',body=first['body'].replace('清晨','早上'))
        second['body_sha256']=prep.sha(second['body']); second['quality_flags']=[]
        docs=[first,second];curate.group_documents(docs)
        jobs=curate.diversity_jobs(docs);self.assertEqual(len(jobs),1)
        dj=jobs[0]
        result=dict(distinct_ids=[],duplicate_groups=[dict(ids=[first['document_id'],second['document_id']],reason='同一浇水事件仅改开头。')],reject_ids=[],notes='两篇为同一事件改写。')
        out=dict(job_id=dj['id'],input_sha256=prep.input_sha(dj),job_sha256=prep.job_sha(dj),finish_reason='eos',raw_text=json.dumps(result,ensure_ascii=False))
        curate.apply_diversity(docs,jobs,[out])
        self.assertEqual({d['similarity_group'] for d in docs},{docs[0]['similarity_group']})
        self.assertTrue(all(d['diversity_review_pass'] for d in docs))
        result['duplicate_groups'][0]['ids'].pop()
        out['raw_text']=json.dumps(result,ensure_ascii=False)
        curate.apply_diversity(docs,jobs,[out])
        self.assertFalse(any(d['diversity_review_pass'] for d in docs))

    def test_size_gate_counts_independent_works_and_requires_real_audit(self):
        docs=[]
        for grade in range(1,7):
            for genre in prep.GENRES:
                for i in range(170):
                    did=f'{grade}-{genre}-{i}'
                    docs.append(dict(document_id=did,grade=grade,genre=genre,split='train',similarity_group=did,
                                     semantic_review_pass=True,diversity_review_pass=True,quality_flags=[],
                                     external_leakage_audit_complete=True,source_kind='synthetic',body_raw='已复审的完整正文。',
                                     body_sha256=prep.sha(did),title='标题',outline=['起因','经过','结果'],material_brief='具体事件',qa=[]))
        self.assertFalse(curate.readiness(docs)['training_ready'])
        selected=curate.audit_selection(docs);self.assertEqual(len(selected),72)
        audits=[dict(document_id=r['document_id'],body_sha256=r['body_sha256'],reviewer='independent reader',
                     independent_of_teacher=True,accept=True,rubric={k:True for k in curate.RUBRIC},issues=[]) for r in selected]
        self.assertTrue(curate.readiness(docs,audits)['training_ready'])
        self.assertFalse(curate.readiness(docs,audits[:-1])['training_ready'])
        for d in docs:d['similarity_group']='same-underlying-work'
        self.assertEqual(curate.readiness(docs,audits)['independent_train_works'],1)
        self.assertFalse(curate.readiness(docs,audits)['training_ready'])


if __name__ == '__main__':
    unittest.main()
