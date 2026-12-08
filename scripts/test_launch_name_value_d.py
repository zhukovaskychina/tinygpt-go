import hashlib
import json
from pathlib import Path
import random
import struct
import tempfile
import unittest

from launch_name_value_d import DrawAudit,verify
from train_binding_course import sample_update


class Source:
    def __init__(self):
        self.members=[[0,1,2],[3,4]]
        self.singletons=[]
        self.by_cap={cap:[i] for i,cap in enumerate(("math","reasoning","chat","essay","tools","cot"))}

    def pair(self,rng):
        return rng.sample(rng.choice(self.members),2)


class LaunchContract(unittest.TestCase):
    def test_observation_keeps_rng_and_rows_identical(self):
        sources=[Source() for _ in range(4)]
        old=Source()
        ref_rng,obs_rng=random.Random(42),random.Random(42)
        audited=DrawAudit(sample_update)
        reference=hashlib.sha256()
        ids={s:i for i,s in enumerate([*sources,old])}
        for _ in range(20):
            expected,counts=sample_update(ref_rng,sources,[30,35,15,20],old,120)
            got,observed_counts=audited(obs_rng,sources,[30,35,15,20],old,120)
            self.assertEqual((expected,counts),(got,observed_counts))
            for s,i in expected:
                reference.update(struct.pack("<BI",ids[s],i))
        self.assertEqual(ref_rng.getstate(),obs_rng.getstate())
        self.assertEqual(audited.snapshot()["row_sequence_sha256"],reference.hexdigest())
        self.assertEqual(set(audited.replay.values()),{160})

    def test_result_requires_ordered_digest_even_when_source_counts_match(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"out").mkdir()
            fake=b"synthetic checkpoint"
            (p/"out"/"candidate.json").write_bytes(fake)
            meta={"inputs":{},"alignment_rows_consumed":2,"alignment_characters_consumed":4,
                  "value_identity_weight":.25,"lm_weight":1,"value_rows_consumed":2,"value_characters_consumed":4,
                  "value_character_mentions_consumed":5,"final_loss":2.,"value_mean_full_vocab_ce_per_eligible_row":1.,
                  "alignment_mean_nll_per_eligible_row":1.,"lm_mean_ce_per_all_rows":.3,"finished_at":"fixture",
                  "checkpoint_sha256":hashlib.sha256(fake).hexdigest(),"steps_done":2}
            for f in ("run.json","candidate.json.meta.json"):
                (p/"out"/f).write_text(json.dumps(meta))
            draws={"steps":2,"row_sequence_sha256":"correct"}
            lock={"expected_draws":draws,"matched_b_fields":{"steps_done":2},"shared":{},"local_training":{}}
            (p/"draws.json").write_text(json.dumps(draws))
            self.assertEqual(verify(p,lock)["draws"],draws)
            (p/"draws.json").write_text(json.dumps(dict(draws,row_sequence_sha256="wrong")))
            with self.assertRaises(ValueError):
                verify(p,lock)


if __name__=="__main__":
    unittest.main()
