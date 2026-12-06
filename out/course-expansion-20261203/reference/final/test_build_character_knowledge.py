import unittest
from build_character_knowledge import make_rows


class CharacterTests(unittest.TestCase):
    def test_facts_only_and_ipa_g_normalized(self):
        raw=[dict(word='明',strokes='8',radicals='日',pinyin='mínɡ',explanation='secret definition',more='')]
        rows,reject=make_rows(raw,{'明'})
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[-1]['messages'][-1]['content'],'míng。')
        self.assertNotIn('secret definition',str([r['messages'] for r in rows]))
        self.assertEqual(rows[0]['messages'][-1]['content'],'8画。')

    def test_polyphone_not_claimed_exhaustive_and_unknown_char_excluded(self):
        raw=[dict(word='行',strokes='6',radicals='行',pinyin='xíng',explanation='另见háng',more='')]
        self.assertEqual(len(make_rows(raw,{'行'})[0]),2)
        self.assertEqual(make_rows(raw,set())[0],[])

    def test_duplicate_entries_reconciled_and_conflicting_fields_quarantined(self):
        raw=dict(word='明',strokes='8',radicals='日',pinyin='míng',explanation='',more='')
        rows,reject=make_rows([raw,dict(raw)],{'明'})
        self.assertEqual(len(rows),3)
        rows,reject=make_rows([raw,dict(raw,strokes='9')],{'明'})
        self.assertNotIn('character_strokes',{r['category'] for r in rows})
        self.assertEqual(reject['conflicting_stroke_fields'],1)


if __name__=='__main__':unittest.main()
