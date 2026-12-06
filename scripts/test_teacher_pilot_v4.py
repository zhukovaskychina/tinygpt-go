import copy
import unittest
from curate_legacy_course import generated_candidate,apply_review,review_red_flags,structure
from prepare_legacy_course_review import job,digest,dumps
from prepare_dialogue_review_v3 import GEN_SYSTEM,GEN_V4_ADDITION,semantic_review_job,corrected_kind

def raw(j,result):return {'job_id':j['id'],'input_sha256':j['metadata']['input_sha256'],'job_sha256':digest(j),'raw_text':dumps(result),'finish_reason':'eos','prompt_tokens':100,'completion_tokens':200,'elapsed_seconds':1}
def row(q,a,cap='chat'):return {'id':'fixture','capability':cap,'category':'short-multiturn','messages':[{'role':'user','content':q},{'role':'assistant','content':a}]}
def positive(r,kind):return {'decision':'accept','confidence':.96,'semantic_category':kind,'reason':'逐条核对了当前题文，未改动原文',
 'checks':{k:True for k in ('age','correctness','persona','history_dependency','naturalness','source_integrity','execution_truth')},
 'evidence':[{'turn':1,'quote':r['messages'][0]['content'],'explanation':'这是当前用户提供的情境，答复与情境一致'}],'messages':r['messages']}

class TeacherV4Tests(unittest.TestCase):
    def pair_fixture(self):
        j=job('generate-natural-dialogue-v4',GEN_SYSTEM+GEN_V4_ADDITION,{'N':2},{'plan':{'turns':2},'output_format':'turn-pairs-v2'},2600,.65)
        r={'turns':[{'user':'我今天想给妹妹做一张卡片，可是手里只有蓝色纸。','assistant':'可以先用蓝色纸做底，你想在卡片上写什么呢？'},
           {'user':'我想祝她生日快乐。你帮我把颜色也说进去好吗？','assistant':'这张蓝色卡片送给你，祝你生日快乐！'}],
           'dependency_checks':[{'assistant_turn':2,'history_turn':1,'evidence_quote':'只有蓝色纸','required_semantics':'卡片用蓝色纸'}],
           'scenario_summary':'用户用有限的蓝纸给妹妹写生日卡'}
        return j,r

    def test_pairs_are_explicit_lossless_and_complete(self):
        j,r=self.pair_fixture();c=generated_candidate(raw(j,r),j)
        self.assertEqual([m['role'] for m in c['messages']],['user','assistant','user','assistant'])
        self.assertEqual(c['generation_raw_turn_pairs'],r['turns'])
        self.assertEqual(c['messages'][2]['content'],r['turns'][1]['user'])
        self.assertEqual(c['review_status'],'PENDING_TEACHER_REVIEW')

    def test_no_role_flip_or_filling_a_missing_speaker(self):
        j,r=self.pair_fixture();r['turns'][0]['user']=''
        with self.assertRaisesRegex(ValueError,'empty'):generated_candidate(raw(j,r),j)
        j,r=self.pair_fixture();r['messages']=[]
        with self.assertRaisesRegex(ValueError,'turns only'):generated_candidate(raw(j,r),j)
        j,r=self.pair_fixture();r['turns'].pop()
        with self.assertRaisesRegex(ValueError,'planned turn'):generated_candidate(raw(j,r),j)

    def test_duplicate_json_keys_cannot_hide_lost_speakers(self):
        j,r=self.pair_fixture();record=raw(j,r)
        record['raw_text']='{"turns":[{"user":"第一句","assistant":"回应","user":"被覆盖的一句"}]}'
        with self.assertRaisesRegex(ValueError,'duplicate JSON'):generated_candidate(record,j)

    def test_exact_quote_must_come_from_earlier_user_body(self):
        j,r=self.pair_fixture();r['dependency_checks'][0]['evidence_quote']='用蓝色纸做底'
        with self.assertRaisesRegex(ValueError,'quote'):generated_candidate(raw(j,r),j)

    def test_labels_are_rejected_anywhere_in_both_roles(self):
        for role_index in (0,1):
            r=row('请听我讲个故事。','好的，我在听。');r['messages'][role_index]['content']+='引用一个【工具】词。'
            with self.assertRaisesRegex(ValueError,'anywhere'):structure(r['messages'])

    def test_v4_requires_integrity_and_execution_checks(self):
        r=row('我给妹妹做了卡片。','你用卡片表达心意，很温暖。');j=semantic_review_job(r,'ordinary_dialogue');result=positive(r,'ordinary_dialogue')
        self.assertIn('PENDING_INDEPENDENT',apply_review(r,raw(j,result),j)['review_status'])
        del result['checks']['execution_truth']
        with self.assertRaisesRegex(ValueError,'execution_truth'):apply_review(r,raw(j,result),j)

    def test_teacher_accept_cannot_bypass_real_failed_examples(self):
        cases=[(row('能帮我们组织一个游戏吗？','我为您生成了私人链接：[链接]'),'ordinary_dialogue','unexecuted'),
          (row('短文：肾萎缩会涉及尿毒症、肾小球与肾衰竭。问题：涉及什么？','尿毒症','reading'),'reading','dense_clinical'),
          (row('短文：粗鳞鮻（学名：，又称白鮻。问题：又称什么？','白鮻','reading'),'reading','missing_fields')]
        for r,kind,flag in cases:
            j=semantic_review_job(r,kind)
            with self.subTest(flag=flag),self.assertRaisesRegex(ValueError,flag):apply_review(r,raw(j,positive(r,kind)),j)

    def test_wrong_category_is_not_forced_to_pass(self):
        r=row('黄河发源于哪个高原？','青藏高原。','knowledge');j=semantic_review_job(r,'knowledge');result=positive(r,'reading')
        with self.assertRaisesRegex(ValueError,'category'):apply_review(r,raw(j,result),j)

    def test_old_math_chat_is_reclassified_but_needs_oracle(self):
        r=row('三角形的内角和是多少度？','180度。');self.assertEqual(corrected_kind(r),'math');j=semantic_review_job(r,'math')
        c=apply_review(r,raw(j,positive(r,'math')),j)
        self.assertEqual(c['capability'],'math');self.assertEqual(c['original_capability'],'chat');self.assertIn('oracle',c['additional_required_gate'])


if __name__=='__main__':unittest.main()
