import tempfile
import unittest
from pathlib import Path
import json
import build_knowledge_course as course


class KnowledgeTests(unittest.TestCase):
    def raw(self, **changes):
        row={'年级':'1小学一年级上册','任务':'选择题','题目':'骆驼刺在沙漠中生存主要依靠什么？',
             '选项':'[根,叶,茎,果实]','答案':0,'解题思路':'根系能深入土壤吸水。因此，正确答案是根。',
             '主题':'生命科学','类别':'植物适应环境','知识点':'根能吸收水分。'}
        return dict(row, **changes)

    def test_index_conclusion_conflict_is_quarantined_not_relabelled(self):
        self.assertEqual(course.admit(self.raw(), '1')[0]['gold_index'],0)
        row,reason=course.admit(self.raw(答案=1),'2')
        self.assertIsNone(row);self.assertEqual(reason,'label_explanation_conflict')

    def test_judgment_answer_and_english_schema(self):
        r=self.raw(任务='判断题',题目='蘑菇是植物。',选项='[Yes,No]',答案=1,
                   解题思路='蘑菇属于真菌。因此，正确答案是No。')
        row,reason=course.admit(r,'3');self.assertIsNone(reason)
        self.assertEqual(row['messages'][-1]['content'],'错误。')
        r={'grade':'小学五年级上册','task':'选择题','question':'哪个数是偶数？',
           'options':['3','4','5'],'answer':'1','solution':'因此，正确答案是4。',
           'theme':'物质科学','category':'示例'}
        self.assertEqual(course.admit(r,'4')[0]['grade'],5)

    def test_no_explicit_conclusion_and_image_are_not_assumed_verified(self):
        self.assertEqual(course.admit(self.raw(解题思路='需要观察植物的根系。'),'5')[1], 'no_unique_explicit_conclusion')
        self.assertEqual(course.admit(self.raw(题目='如图所示，这是什么？'),'6')[1], 'requires_missing_visual_context')

    def test_conflicting_explicit_judgments_rejected_in_either_order(self):
        for text in ('这种说法是正确的。但是最终正确答案是No。','正确答案是No。但是这种说法是正确的。'):
            row,reason=course.admit(self.raw(任务='判断题',题目='示例判断。',选项='[Yes,No]',答案=0,解题思路=text),'conflict')
            self.assertIsNone(row);self.assertEqual(reason,'conflicting_explicit_conclusions')

    def test_document_identity_ignores_option_order_but_preserves_decimals(self):
        self.assertEqual(course.document_key('光 是什么？',['甲','乙']),course.document_key('光是什么。',['乙','甲']))
        self.assertNotEqual(course.document_key('1.2米',['甲','乙']),course.document_key('12米',['甲','乙']))
        self.assertNotEqual(course.document_key('哪一项',['50%','30%']),course.document_key('哪一项',['50','30']))
        self.assertEqual(course.canonical_text('50％'),course.canonical_text('50%'))

    def test_content_group_split_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.json';source.write_text(json.dumps({'1':self.raw(),'2':self.raw(),'3':self.raw(答案=1)},ensure_ascii=False),encoding='utf-8')
            result=course.build_course(source,root/'out')
            self.assertEqual(result['accepted_unique_questions'],1)
            self.assertEqual(result['rejected']['duplicate_question'],1)
            self.assertEqual(result['rejected']['label_explanation_conflict'],1)
            for split in ('train','opened-dev','opened-test'):
                for line in (root/'out'/f'{split}.jsonl').read_text(encoding='utf-8').splitlines():
                    row=json.loads(line)
                    self.assertNotIn('根系能深入土壤吸水',row['messages'][-1]['content'])
            with self.assertRaises(FileExistsError):course.build_course(source,root/'out')


if __name__=='__main__':unittest.main()
