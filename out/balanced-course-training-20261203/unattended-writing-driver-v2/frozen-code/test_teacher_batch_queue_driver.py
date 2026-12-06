import json,tempfile,unittest
from pathlib import Path
import teacher_batch_queue_driver as d

def test_fixture(root):
 state=root/'state';queue=root/'queue';persona=root/'persona.json';vocab=root/'vocab.json';base=root/'baseline.jsonl';jobs=root/'jobs.jsonl';qs=root/'questions.jsonl'
 persona.write_text(json.dumps(dict(name='甲',city='乙',grade='一年级',father='丙')),encoding='utf8');vocab.write_text(json.dumps(dict(vocabulary='问答：\n')),encoding='utf-8-sig')
 base.write_text(d.canonical(dict(parent_id='old',whitespace_removed_body_sha256=d.textsha('已有正文')))+'\n',encoding='utf8')
 jj=[dict(id='p'+str(i),system='只写正文',prompt='写故事',metadata=dict(original_work_id='p'+str(i),grade=6)) for i in range(2)]
 jobs.write_text(''.join(d.canonical(j)+'\n' for j in jj),encoding='utf8');qs.write_text(''.join(d.canonical(dict(parent_document_id=j['id'],question='请写一个故事。'))+'\n' for j in jj),encoding='utf8')
 bound=lambda p:dict(path=str(p),sha256=d.sha(p))
 payload=dict(schema='teacher-batch-driver-v1',workspace_root=str(root),queue=str(queue),target_total=3,baseline=dict(bound(base),rows=1),persona=bound(persona),vocab=bound(vocab),encoder_dir=str(Path(d.__file__).parent),batches=[dict(id='fake_batch',jobs=bound(jobs),questions=bound(qs),raw_path=str(root/'raw.jsonl'),parent_ids=['p0','p1'])])
 plan=root/'plan.json';plan.write_text(json.dumps(payload),encoding='utf8');return plan,state

def fake_complete(driver,bodies,pending=None,stop='eos'):
 pending=pending or next((driver.queue/'pending').glob('*.json'));request=d.load(pending);jobs=d.rows(request['input_path']);out=Path(request['out_path']);out.parent.mkdir(parents=True,exist_ok=True)
 result=[dict(job_id=j['id'],job_sha256=d.digest(j),input_sha256=d.digest(dict(system=j['system'],prompt=j['prompt'])),raw_text=b,finish_reason=stop,observed_stop_token_id=2 if stop=='eos' else None,effective_eos_token_ids=[2]) for j,b in zip(jobs,bodies)]
 out.write_text(''.join(d.canonical(r)+'\n' for r in result),encoding='utf8');pending.rename(driver.queue/'done'/pending.name)

class DriverTests(unittest.TestCase):
 def test_existing_queue_is_not_republished(self):
  with tempfile.TemporaryDirectory() as td:
   plan,state=test_fixture(Path(td));driver=d.Driver(plan,state);driver.tick();pending=list((driver.queue/'pending').glob('*.json'));self.assertEqual(len(pending),1)
   payload=pending[0].read_bytes();driver=d.Driver(plan,state);driver.tick();self.assertEqual(pending[0].read_bytes(),payload)
   running=driver.queue/'running'/pending[0].name;pending[0].rename(running);driver=d.Driver(plan,state);driver.tick();self.assertEqual(running.read_bytes(),payload);self.assertFalse(list((driver.queue/'pending').glob('*.json')))
   fake_complete(driver,['原文甲','原文乙'],running);driver=d.Driver(plan,state);driver.tick();self.assertEqual(driver.summary()['accepted_new'],2)
 def test_baseline_duplicate_retry_once_and_shortfall(self):
  with tempfile.TemporaryDirectory() as td:
   plan,state=test_fixture(Path(td));driver=d.Driver(plan,state);driver.tick();fake_complete(driver,['已有正文','新增正文']);driver.tick();self.assertEqual(driver.summary()['accepted_new'],1)
   retry=list((driver.queue/'pending').glob('*retry1.json'));self.assertEqual(len(retry),1)
   fake_complete(driver,['已有正文'],retry[0]);driver.tick();self.assertEqual(driver.summary()['status'],'shortfall');self.assertEqual(driver.summary()['remaining'],1);self.assertEqual(len(list((driver.queue/'pending').glob('*.json'))),0)
  with tempfile.TemporaryDirectory() as td:
   plan,state=test_fixture(Path(td));driver=d.Driver(plan,state);driver.tick();fake_complete(driver,['已有正文','已有正文']);driver.tick();retry=next((driver.queue/'pending').glob('*retry1.json'));fake_complete(driver,['部分成功新文','已有正文'],retry);driver.tick();self.assertEqual(driver.summary()['status'],'shortfall')
   restarted=d.Driver(plan,state);restarted.tick();self.assertEqual(restarted.summary()['accepted_new'],1);self.assertEqual(restarted.summary()['status'],'shortfall');self.assertFalse(list((restarted.queue/'pending').glob('*.json')))
 def test_restart_after_acceptance_before_receipt_is_idempotent(self):
  with tempfile.TemporaryDirectory() as td:
   plan,state=test_fixture(Path(td));driver=d.Driver(plan,state);driver.tick();fake_complete(driver,['新\n正文甲','新正文乙'])
   original=driver.receipt
   def interrupted(*a,**k):raise KeyboardInterrupt()
   driver.receipt=interrupted
   with self.assertRaises(KeyboardInterrupt):driver.tick()
   driver=d.Driver(plan,state);driver.tick();self.assertEqual(driver.summary()['accepted_new'],2);self.assertEqual(driver.summary()['status'],'complete');self.assertEqual(len(list((state/'accepted').glob('*.json'))),2);self.assertEqual(driver.accepted['p0']['single_paragraph_body'],'新正文甲');self.assertIn('\n',driver.accepted['p0']['raw_body'])
 def test_target_already_met_and_caps_never_count(self):
  with tempfile.TemporaryDirectory() as td:
   plan,state=test_fixture(Path(td));payload=json.loads(plan.read_text());payload['target_total']=1;payload['batches']=[];plan.write_text(json.dumps(payload));driver=d.Driver(plan,state);driver.tick();self.assertEqual(driver.summary()['status'],'complete');self.assertFalse(list((driver.queue/'pending').glob('*.json')))
  with tempfile.TemporaryDirectory() as td:
   plan,state=test_fixture(Path(td));driver=d.Driver(plan,state);driver.tick();fake_complete(driver,['未结束甲','未结束乙'],stop='length');driver.tick();self.assertEqual(driver.summary()['accepted_new'],0)
 def test_request_mismatch_and_source_drift_fail_closed(self):
  with tempfile.TemporaryDirectory() as td:
   plan,state=test_fixture(Path(td));driver=d.Driver(plan,state);driver.tick();pending=next((driver.queue/'pending').glob('*.json'));request=d.load(pending);request['input_sha256']='0'*64;pending.write_text(d.canonical(request))
   with self.assertRaisesRegex(ValueError,'identity differs'):driver.tick()
  with tempfile.TemporaryDirectory() as td:
   plan,state=test_fixture(Path(td));driver=d.Driver(plan,state);(Path(td)/'questions.jsonl').write_text('{}\n')
   with self.assertRaisesRegex(ValueError,'source drift'):driver.tick()
if __name__=='__main__':unittest.main()
