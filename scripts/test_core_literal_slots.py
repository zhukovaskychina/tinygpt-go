import copy,unittest
from core_literal_slots import with_literal_slots

class LiteralSlots(unittest.TestCase):
 def fixture(self):
  return dict(critical_span_contract='literal-slots-v1',messages=[dict(role='user',content='请读编号0ABC123'),dict(role='assistant',content='编号是0ABC123。')],critical_spans=[dict(message_index=1,start=3,end=10)],metadata=dict(critical_values=['0ABC123']))
 def test_whole_alphanumeric_slot_is_preserved(self):
  row=self.fixture();before=copy.deepcopy(row)
  actual=with_literal_slots(lambda r:dict(r,critical_spans=[]))(row)
  self.assertEqual(actual['critical_spans'],before['critical_spans']);self.assertEqual(row,before)
 def test_existing_unmarked_sources_keep_original_annotation(self):
  row=dict(messages=[dict(role='user',content='甲在花园'),dict(role='assistant',content='甲在花园')]);sentinel=object()
  self.assertIs(with_literal_slots(lambda r:sentinel)(row),sentinel)
 def test_partial_or_input_or_unsupervised_slot_rejects(self):
  for change in ('partial','input','unselected'):
   row=self.fixture()
   if change=='partial':row['critical_spans'][0]['end']=4
   elif change=='input':row['critical_spans'][0]['message_index']=0
   else:row['supervised_message_indices']=[3]
   with self.assertRaises(ValueError):with_literal_slots(lambda r:r)(row)
 def test_unknown_contract_does_not_silently_fallback(self):
  row=self.fixture();row['critical_span_contract']='misspelled'
  with self.assertRaises(ValueError):with_literal_slots(lambda r:r)(row)
if __name__=='__main__':unittest.main()
