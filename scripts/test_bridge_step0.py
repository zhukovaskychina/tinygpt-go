import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import bridge_step0 as cache
from test_train_binding_course import ROOT,torch


def fixture(origin):
    frozen=ROOT/"out/bridge-trainer-20261202-v1"
    lock=cache.read(frozen/"c-references.json")
    bridge=cache.read(frozen/"bridge-lock.json")
    stage=origin/"evaluations/step-0"
    stage.mkdir(parents=True)
    reg={"c":{"sha256":"a"*64},"matrix_cases":lock["a"]["matrix/cases.jsonl"],"python_sha256":"python",
         "bridge_lock_sha256":cache.digest(frozen/"bridge-lock.json"),"bridge_lock_path":str(frozen/"bridge-lock.json"),
         "options":{"eval_batch":16,"device":"cpu"},"packet_sha256":cache.V1_PACKET}
    cache.save(origin/"inputs.json",reg)
    identity={"step":0,"checkpoint_sha256":reg["c"]["sha256"],"input_lock_sha256":cache.digest(origin/"inputs.json")}
    cache.save(stage/"identity.json",identity)
    cache.save(stage/"report.json",{**identity,"fixture":True})
    # Start with policies that the actual three frozen scorers emitted on CPU or GPU.
    char=cache.read(ROOT/"out/reasoning-expansion/clean-goal-20261201/char-2k-paired/progress-evals/char-2000/dev/inputs.json")
    old=cache.read(ROOT/"out/mixed-training-fit-cpu-smoke-20261202/inputs.json")
    for panel,names in cache.PANELS.items():
        dest=stage/panel/"attempt-1"
        dest.mkdir(parents=True)
        for n in names:
            if n.endswith("raw.jsonl"): (dest/n).write_text('{}\n',encoding="utf8")
        for n in names:
            if n.endswith("summary.json"): cache.save(dest/n,{"raw_sha256":cache.digest(dest/n.replace("summary.json","raw.jsonl"))})
        if "inputs.json" in names:
            if panel=="char-dev":
                policy={**char,"model_sha256":reg["c"]["sha256"],"persona_sha256":lock["persona_sha256"],"torch":str(torch.__version__)}
            elif panel=="original-fit":
                policy={**old,"sha256":{**old["sha256"],"model":reg["c"]["sha256"],"persona":lock["persona_sha256"]},
                        "limit_scenes":0,"torch_version":str(torch.__version__)}
            else:
                policy=cache.read(ROOT/"out/entity-bridge-v2-20261202/A-smoke/inputs.json")
                policy.update(split=panel,limit_scenes=0,torch=str(torch.__version__))
                policy["sha256"].update({s:bridge["files"][f"{panel}-{s}.jsonl"] for s in policy["stages"]})
                policy["sha256"].update(degree_control=bridge["files"][f"degree-control-{panel}.jsonl"],model=reg["c"]["sha256"])
            policy.update(tokens=32,device="cpu",batch_size=16)
            cache.save(dest/"inputs.json",policy)
        outputs={n:cache.digest(dest/n) for n in names if n!="inputs.json" or panel in ("fit","dev")}
        cache.save(dest.parent/"completed.json",{"attempt":"attempt-1","outputs":outputs})
    return reg,stage,frozen


@unittest.skipUnless(torch,"requires CPU PyTorch")
class BaselineOnly(unittest.TestCase):
    def test_raw_copy_new_identity_and_protocol_rejection(self):
        with tempfile.TemporaryDirectory() as wd:
            p=Path(wd)
            reg,stage,bundle=fixture(p/"e")
            target=p/"f/evaluations/step-0"
            _,_,sha=cache.census(p/"e")
            with patch.object(cache,"__file__",str(bundle/"bridge_step0.py")):
                cache.materialize(p/"e",target,reg,sha)
                self.assertTrue((target/"origin.json").is_file())
                self.assertFalse((target/"identity.json").exists())
                self.assertFalse((target/"report.json").exists())
                for bad in ({"options":{"device":"cpu","eval_batch":8}},{"c":{"sha256":"b"*64}},{"bridge_lock_sha256":"other"}):
                    with self.assertRaises(ValueError):
                        cache.materialize(p/"e",p/"bad",{**reg,**bad},sha)
                policy=stage/"original-fit/attempt-1/inputs.json"
                record=cache.read(policy)
                record["sha256"]["registry"]="wrong selection"
                cache.save(policy,record)
                changed=cache.census(p/"e")[2]
                self.assertNotEqual(sha,changed)
                with self.assertRaisesRegex(ValueError,"incompatible source inference"):
                    cache.materialize(p/"e",p/"bad",reg,changed)
            raw=stage/"matrix/attempt-1/raw.jsonl"
            raw.write_text("changed",encoding="utf8")
            with self.assertRaisesRegex(ValueError,"SHA differs"):
                cache.census(p/"e")
            self.assertNotEqual(raw.read_bytes(),(target/"matrix/attempt-1/raw.jsonl").read_bytes())


if __name__=="__main__":
    unittest.main()
