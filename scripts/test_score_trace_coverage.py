import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from score_trace_coverage import bind_source


class CoverageScoreTests(unittest.TestCase):
    def fixture(self,directory,relative="common/dev.proof.jsonl",arm="small"):
        root=Path(__file__).resolve().parents[1]/"data/babi-trace-coverage/v1"
        source=Path(directory)/relative;source.parent.mkdir(parents=True);payload=(root/relative).read_bytes();source.write_bytes(payload)
        manifest=Path(directory)/"manifest.json";raw=(root/"manifest.json").read_bytes();manifest.write_bytes(raw);m=json.loads(raw)
        key=str(source.resolve());report=dict(cases=key,model="model",answer_format="proof",sha256={key:hashlib.sha256(payload).hexdigest(),"training":m["files"][arm+"/train.proof.jsonl"]["sha256"],"model":"a"*64,"persona":m["files"]["persona.json"]["sha256"]})
        return source,manifest,report,m

    def test_train_cases_cannot_mask_opposite_arm_training(self):
        for arm,opposite in (("small","wide"),("wide","small")):
            with self.subTest(arm=arm),tempfile.TemporaryDirectory() as directory:
                source,manifest,report,m=self.fixture(directory,arm+"/train.proof.jsonl",arm)
                bind_source(source,manifest,report,arm)
                report["sha256"]["training"]=m["files"][opposite+"/train.proof.jsonl"]["sha256"]
                with self.assertRaises(ValueError):bind_source(source,manifest,report,arm)

    def test_common_cases_require_correct_training_arm(self):
        with tempfile.TemporaryDirectory() as directory:
            source,manifest,report,_=self.fixture(directory)
            rows,entry,_=bind_source(source,manifest,report,"small")
            self.assertEqual(len(rows),384);self.assertEqual(entry["arm"],"common")
            with self.assertRaises(ValueError):bind_source(source,manifest,report,"wide")

    def test_partial_or_changed_metadata_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source,manifest,report,_=self.fixture(directory)
            rows=[json.loads(x) for x in source.read_text(encoding="utf-8").splitlines()]
            rows[0]["counterfactual_group"]="forged-parent"
            source.write_text("\n".join(json.dumps(x,ensure_ascii=False) for x in rows)+"\n",encoding="utf-8")
            with self.assertRaises(ValueError):bind_source(source,manifest,report,"small")
            source.write_text(json.dumps(rows[0],ensure_ascii=False)+"\n",encoding="utf-8")
            report["sha256"][report["cases"]]=hashlib.sha256(source.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):bind_source(source,manifest,report,"small")

    def test_training_file_arm_and_source_group_distribution(self):
        with tempfile.TemporaryDirectory() as directory:
            source,manifest,report,_=self.fixture(directory,"wide/train.proof.jsonl","wide")
            rows,entry,_=bind_source(source,manifest,report,"wide")
            self.assertEqual(len(rows),768)
            self.assertEqual(len(entry["connected_group_counts"]),63)
            self.assertIn(24,entry["connected_group_counts"].values())
            with self.assertRaises(ValueError):bind_source(source,manifest,report,"small")


if __name__=="__main__":unittest.main()
