import copy
import json
import unittest
import tempfile
from pathlib import Path
from contextlib import redirect_stdout
import io
from curate_legacy_course import classify,verify_math,verify_tools,verify_size,apply_review,generated_candidate,parse_teacher,ingest
from prepare_legacy_course_review import dumps,digest,job,review_job,generation_jobs


def row(q,a,cap='math',**kw):
    return dict(id='test',capability=cap,messages=[{'role':'user','content':q},{'role':'assistant','content':a}],**kw)


def output(j,result,finish='eos'):
    return {'job_id':j['id'],'input_sha256':j['metadata']['input_sha256'],'job_sha256':digest(j),
            'raw_text':dumps(result),'finish_reason':finish,'prompt_tokens':100,'completion_tokens':100,'elapsed_seconds':1}


class LegacyCurationTests(unittest.TestCase):
    def test_question_not_metadata_recomputed(self):
        r=row('请计算12加19。','答案：31。',answer='999',num_a=500)
        self.assertEqual(verify_math(r)['expected'],'31')
        r['messages'][1]['content']='答案：32。'
        with self.assertRaisesRegex(ValueError,'incorrect answer'):verify_math(r)

    def test_exact_fraction_precedence_and_parens(self):
        for q,a,expected in [('请计算3.3乘9.8。','答案：32.34。','1617/50'),
            ('请计算11分之3除以5分之2。','答案：22分之15。','15/22'),
            ('请计算44加9乘5减11。','答案：78。','78'),
            ('请计算42加57的和乘5减104。','答案：391。','391')]:
            self.assertEqual(verify_math(row(q,a))['expected'],expected)

    def test_no_final_answer_only_trace_certification(self):
        with self.assertRaisesRegex(ValueError,'trace'):
            verify_math(row('请计算3加4。','推导：3+4=99；答案：7。'))
        with self.assertRaisesRegex(ValueError,'unsupported'):
            verify_math(row('x乘x等于25，求x。','答案：x=5。'))
        with self.assertRaisesRegex(ValueError,'simplest'):
            verify_math(row('请把4分之2化成最简分数。','答案：4分之2。'))

    def test_core_trace_checked_full_text(self):
        r=row('请计算13-0，写出简短的计算说明和结果。','从13中去掉0，结果是13。')
        self.assertEqual(verify_math(r)['expected'],'13')
        r['messages'][1]['content']='从13中去掉1，结果是13。'
        with self.assertRaises(ValueError):verify_math(r)

    def test_units_ignore_distractor_but_require_correct_dimension(self):
        r=row('目标量：641角。目标量换成分后是多少？无关记录：906秒。只给答案，格式为“答案：数字加单位。”','答案：6410分。')
        self.assertEqual(verify_math(r)['expected'],'6410')
        r['messages'][1]['content']='答案：6410秒。'
        with self.assertRaises(ValueError):verify_math(r)

    def test_actual_size_relation_and_cycle(self):
        r=row('请根据已知信息回答。甲比乙小。乙比丙小。甲比丙小吗？','答案：是。','reasoning')
        self.assertEqual(verify_size(r)['expected'],'是')
        r['messages'][0]['content']='请根据已知信息回答。甲比乙大。乙比甲大。甲比乙大吗？'
        with self.assertRaisesRegex(ValueError,'cycle'):verify_size(r)

    def test_tool_result_and_args_must_follow_request(self):
        r=row('帮我算27乘8。','调用：{"name":"multiply","arguments":{"a":27,"b":8}}','tools')
        r['messages'] += [{'role':'user','content':'结果：216'},{'role':'assistant','content':'27乘8等于216。'}]
        self.assertEqual(verify_tools(r)['result'],216)
        r['messages'][2]['content']='结果：999'
        with self.assertRaises(ValueError):verify_tools(r)

    def test_math_followups_not_chat(self):
        self.assertEqual(classify(row('小明有180个苹果，吃了164个，还剩多少个？','16个。','chat',kind='ellipsis')),'math_followup')

    def test_review_hash_length_and_source_are_binding(self):
        r=row('我把画送给老师了。','老师收到你的心意，一定很温暖。','chat')
        j=review_job(r)
        result={'decision':'accept','confidence':.95,'category':'ordinary_dialogue','reason':'对送画作了具体回应',
                'checks':{'age':True,'correctness':True,'persona':True,'naturalness':True,'history_dependency':False},
                'evidence':[{'turn':1,'quote':'画送给老师','explanation':'回复针对送画'}],'messages':r['messages']}
        self.assertIn('PENDING_INDEPENDENT',apply_review(r,output(j,result),j)['review_status'])
        with self.assertRaises(ValueError):apply_review(r,output(j,result,'length'),j)
        raw=output(j,result);raw['job_sha256']='wrong'
        with self.assertRaises(ValueError):apply_review(r,raw,j)
        result['messages']=copy.deepcopy(r['messages']);result['messages'][0]['content']='老师给我送画。'
        with self.assertRaisesRegex(ValueError,'original user'):apply_review(r,output(j,result),j)

    def test_reading_review_cannot_rewrite_source_or_invent_quote(self):
        r=row('短文：小鸟停在树上。问题：小鸟停在哪里？','树上','reading')
        j=review_job(r);result={'decision':'revise','confidence':.95,'category':'reading','reason':'修订',
          'checks':{'age':True,'correctness':True,'persona':True,'naturalness':True},'evidence':[{'quote':'树上','explanation':'原文位置'}],
          'messages':copy.deepcopy(r['messages'])}
        result['messages'][1]['content']='屋顶'
        with self.assertRaisesRegex(ValueError,'original quote'):apply_review(r,output(j,result),j)

    def test_generated_history_quote_and_actual_turn_count(self):
        j=next(x for x in generation_jobs(20) if x['metadata']['plan']['turns']==2)
        ms=[{'role':'user','content':'今天我把画送给老师了。'},{'role':'assistant','content':'你想用画表达什么呢？'},
            {'role':'user','content':'谢谢她一直鼓励我。能帮我写一句话吗？'},{'role':'assistant','content':'老师，谢谢您一直鼓励我，这幅画送给您。'}]
        result={'messages':ms,'scenario_summary':'送画感谢老师','dependency_checks':[{'assistant_turn':2,'history_turn':1,'evidence_quote':'画送给老师','required_semantics':'礼物是一幅画'}]}
        self.assertTrue(generated_candidate(output(j,result),j)['synthetic'])
        result['dependency_checks'][0]['evidence_quote']='一只小狗'
        with self.assertRaisesRegex(ValueError,'quote'):generated_candidate(output(j,result),j)

    def test_real_ingest_rejects_changed_source_and_never_marks_ready(self):
        r=row('我把画送给老师了。','你用画表达心意，很温暖。','chat');j=review_job(r)
        changed=copy.deepcopy(r);changed['messages'][0]['content']='我把画送给同学了。'
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            for name,records in [('jobs',[j]),('raw',[output(j,{})]),('candidates',[changed])]:
                (p/name).write_text(''.join(dumps(x)+'\n' for x in records),encoding='utf-8')
            with redirect_stdout(io.StringIO()):ingest(p/'jobs',p/'raw',p/'result','review',p/'candidates')
            manifest=json.loads((p/'result/manifest.json').read_text(encoding='utf-8'))
            self.assertFalse(manifest['training_ready'])
            self.assertEqual(manifest['counts']['rejected:source row changed after job preparation'],1)
            self.assertEqual((p/'result/teacher-reviewed.jsonl').read_text(encoding='utf-8'),'')


if __name__=='__main__':unittest.main()
