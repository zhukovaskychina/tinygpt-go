"""CPU-only contract tests. All checkpoints and model outputs here are generated fixtures."""
from argparse import Namespace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_char_identity_continuation as run


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.a = Namespace(a=self.base/"a", char=self.base/"ch", legacy=self.base/"lg",
                           persona=self.base/"persona.json",init=self.base/"init.json",out=self.base/"out",
                           replay=None,replay_sha=None)
        self.bundle = self.base/"bundle"
        for p in (self.a.a, self.a.char, self.a.legacy, self.bundle):
            p.mkdir()
        bundle_patch = patch.object(run,"BUNDLE",self.bundle)
        bundle_patch.start()
        self.addCleanup(bundle_patch.stop)
        self.cfg = {"vocab_size":4161,"context":1024,"dim":384,"heads":12,"layers":9,"fused":True,"gelu":True}
        self.trainer = self.a.a/run.TRAINER
        self.trainer.parent.mkdir(parents=True)
        self.trainer.write_text("fixture only")
        self.replay = self.a.a/"replay/replay.jsonl"
        self.replay.parent.mkdir()
        self.write_replay(self.replay,run.ABILITIES)
        self.a.persona.write_text("{}")
        for path in (self.a.char/"persona.json", self.a.legacy/"persona.json"):
            path.write_text("{}")
        parser=self.a.legacy/"strict-labels"
        parser.write_text("parser fixture");parser.chmod(0o755)
        self.lock={"a":{run.TRAINER:run.digest(self.trainer),"replay/replay.jsonl":run.digest(self.replay)},
                   "char":{},"legacy":{},"bundle":{},"persona_sha256":run.digest(self.a.persona),
                   "model_config":self.cfg}
        run.save(self.bundle/"lock.json",self.lock)
        self.a.init.write_text(json.dumps({"config":self.cfg,"weights":[]}))
        self.a.expected_sha = run.digest(self.a.init)
        self.sidecar = Path(str(self.a.init)+".meta.json")
        self.meta = dict(checkpoint_config=self.cfg,checkpoint_sha256=self.a.expected_sha,deployment=False,
                         status="finished",steps=10000,steps_done=10000,finished_at="2026-12-02T00:00:00+08:00",
                         inputs={"trainer":{"sha256":run.digest(self.trainer)}})
        run.save(self.sidecar,self.meta)

    @staticmethod
    def write_replay(dest,abilities):
        dest.write_text("".join(json.dumps({"capability":k})+"\n" for k in abilities))

    def test_original_and_alternative_sampling(self):
        _,r=run.preflight(self.a)
        self.assertEqual(r["replay"]["rows_by_capability"],dict.fromkeys(run.ABILITIES,1))
        cmd=run.training(self.a)
        self.assertEqual([cmd[i+1] for i,v in enumerate(cmd) if v=="--new"],
                         [*(self.bundle/f"train-{s}.jsonl" for s in run.CHAR_STAGES),
                          *(self.a.a/s for s in run.OLD_NEW)])
        self.assertEqual(cmd[cmd.index("--weights")+1],"45,25,5,5,8,6,2,4")
        for k,v in {"batch":"120","steps":"10000","lr":"0.0001","seed":"42","log-every":"250","save-every":"1000"}.items():
            self.assertEqual(cmd[cmd.index("--"+k)+1],v)
        self.a.replay=self.base/"alternate.jsonl"
        self.write_replay(self.a.replay,(*run.ABILITIES,"reasoning"))
        self.a.replay_sha=run.digest(self.a.replay)
        _,r=run.preflight(self.a)
        self.assertEqual(r["replay"]["rows_by_capability"]["reasoning"],2)
        self.assertEqual(run.training(self.a)[cmd.index("--replay")+1],self.a.replay)

    def test_bad_initialization_fails(self):
        for k,v in (("deployment",True),("checkpoint_sha256","0"*64),("steps_done",9000),("status","stopped")):
            run.save(self.sidecar,dict(self.meta,**{k:v}))
            with self.assertRaises(ValueError):
                run.preflight(self.a)
        run.save(self.sidecar,self.meta)
        self.a.init.write_text("bad ckpt")
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):
            run.preflight(self.a)
        self.a.init.write_text(json.dumps({"config":dict(self.cfg,heads=1)}))
        self.a.expected_sha=run.digest(self.a.init)
        run.save(self.sidecar,dict(self.meta,checkpoint_sha256=self.a.expected_sha))
        with self.assertRaisesRegex(ValueError,"topology"):
            run.preflight(self.a)

    def test_bad_replay_or_changed_a_fails(self):
        self.a.replay=self.base/"other"
        self.write_replay(self.a.replay,run.ABILITIES[:-1])
        with self.assertRaisesRegex(ValueError,"supply both"):
            run.preflight(self.a)
        self.a.replay_sha="0"*64
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):
            run.preflight(self.a)
        self.a.replay_sha=run.digest(self.a.replay)
        with self.assertRaisesRegex(ValueError,"all six"):
            run.preflight(self.a)
        self.trainer.write_text("tampered")
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):
            run.preflight(self.a)

    def test_all_evaluations_anchor_one_checkpoint(self):
        candidate=self.a.out/"train/candidate.json"
        jobs=dict((name,(cmd,outputs)) for name,cmd,outputs in run.eval_jobs(self.a,candidate))
        self.assertEqual(len(jobs),11)
        for name,(cmd,outputs) in jobs.items():
            self.assertIn("{out}",cmd)
            if name!="six-init":
                self.assertIn(candidate,cmd)
            if name in ("legacy","six-init"):
                self.assertIn(self.a.init,cmd)
            self.assertTrue(any(out.endswith(".jsonl") for out in outputs))
        x={k:dict(cases=100,cases_correct=25) for k in run.ABILITIES}
        y={**x,"chat":dict(cases=100,cases_correct=20),"tools":dict(cases=100,cases_correct=19)}
        self.assertEqual(run.matrix_gate(x,y)["regressions_over_five_points"],["tools"])


if __name__=="__main__":
    unittest.main()
