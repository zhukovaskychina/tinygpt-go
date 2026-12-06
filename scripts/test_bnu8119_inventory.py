"""Privacy candidate precision and source-accounting checks, not a quality pass."""
import unittest
import prepare_bnu8119_inventory as inv


class InventoryTests(unittest.TestCase):
    def test_generic_school_and_grade_are_not_real_address(self):
        for text in ('我们学校很美丽。','我爱我们的小学。','我的中学生活很美好。',
                     '因为上小学的时候我很高兴。','我是一名小学生。','我们在学校里玩。',
                     '我的学校有一个操场。','我们五年级去春游。','我从这个故事当中学到道理。',
                     '我已经读完了小学。','林楠考进了重点中学。','电话：“儿子，回来吧。”',
                     '学校：某某实验学校','这是结尾。于是我'):
            self.assertEqual(inv.privacy_candidates(text),[],text)

    def test_specific_candidates_are_recorded_with_literal_offsets(self):
        for text,kind in [('学校：育才小学','explicit_byline_or_school_field'),
                          ('我在北京育才小学读书。','named_institution_candidate'),
                          ('联系电话：13812345678','phone_candidate'),
                          ('我住在长安路12号。','street_number_candidate'),
                          ('作者：王小明','explicit_byline_or_school_field'),
                          ('我是五年三班的学生。','class_identifier_candidate')]:
            hits=inv.privacy_candidates(text)
            self.assertIn(kind,[x['kind'] for x in hits],text)
            for x in hits:self.assertEqual(text[x['start']:x['end']],x['quote'])

    def test_source_mapping_and_complement_are_independent_of_lookup(self):
        mapping=inv.rows(inv.MAP)
        actual={i for row in mapping for i in row['bnu_raw_indices']}
        self.assertEqual(len(actual),1939)
        self.assertEqual(len(inv.rows(inv.PRIMARY))-len(actual),6180)


if __name__=='__main__':unittest.main()
