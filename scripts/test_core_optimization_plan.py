import copy,json,os,unittest
from pathlib import Path
from core_optimization_plan import integrate_weights,SOURCES

class CourseWeights(unittest.TestCase):
 def setUp(self):
  root=Path(__file__).resolve().parents[1]
  manifest=Path(os.environ.get('TINYGPT_LEARNING_UNIT_MANIFEST',str(root/'out/elementary-learning-unit-repair-20261205-v1/package/manifest.training.json')))
  self.manifest=json.loads(manifest.read_text(encoding='utf8'))
 def test_teacher_weights_and_old_replay_are_unchanged(self):
  m=self.manifest;actual=integrate_weights(m['pools'],m['component_weights'])
  for key,desc in m['pools'].items():
   if desc['replay_class']=='old' or desc['capability'] in ('essay','dialogue','knowledge','poetry','reading'):
    self.assertEqual(actual[key],m['component_weights'][key])
  self.assertAlmostEqual(sum(actual[k] for k,d in m['pools'].items() if d['replay_class']=='old'),.4)
 def test_all_six_totals_are_preserved(self):
  m=self.manifest;actual=integrate_weights(m['pools'],m['component_weights']);six={}
  caps={k:v['capability'] for k,v in m['pools'].items()};caps.update({k:v['capability'] for k,v in SOURCES.items()})
  for key,w in actual.items():
   c=caps[key];c='dialogue' if c in ('dialogue','poetry','knowledge','reading','user_state') else c
   six[c]=six.get(c,0)+w
  for cap,w in dict(dialogue=.25,essay=.2,math=.15,reasoning=.15,tools=.15,cot=.1).items():self.assertAlmostEqual(six[cap],w)
  self.assertEqual(len(actual),33)
 def test_unknown_or_insufficient_donor_rejects(self):
  m=self.manifest;weights=copy.deepcopy(m['component_weights']);weights['math.new']=.001
  with self.assertRaises(ValueError):integrate_weights(m['pools'],weights)
  pools=copy.deepcopy(m['pools']);pools['math.new']['replay_class']='old'
  with self.assertRaises(ValueError):integrate_weights(pools,m['component_weights'])
if __name__=='__main__':unittest.main()
