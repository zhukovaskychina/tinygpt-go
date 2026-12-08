import json
import random
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from train_binding_course import (
    CAPS, Corpus, UnseenFirstSampler, loss_sum, microbatches,
    parse_replay_cap_weights, quota_counts, quota_counts_multi, sample_update,
)

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT/"tools"
try:
    import numpy
    import torch
except ImportError:
    torch = None


def row(q, answer="好", **fields):
    return {"messages":[{"role":"user","content":q},{"role":"assistant","content":answer}],**fields}


def fixture(folder):
    new, replay = folder/"new.jsonl", folder/"replay.jsonl"
    rows = [row("甲",group="a"),row("乙",group="a"),row("丙",group="a"),row("丁"),row("甲乙")]
    rows[-1]["messages"][0]["content"] *= 10
    new.write_text("\n".join(json.dumps(r) for r in rows)+"\n",encoding="utf-8")
    replay.write_text("\n".join(json.dumps(row("乙",capability=c)) for c in CAPS)+"\n",encoding="utf-8")
    return new,replay


class BatchContract(unittest.TestCase):
    def test_exact_replay_draws_and_no_microbatch_loss(self):
        def encode(row,enc,prefix):
            size = len(row["messages"][0]["content"])+4
            return [0]*(size-1)+[1],[False]*(size-1)+[True]
        with tempfile.TemporaryDirectory() as td:
            n,r=fixture(Path(td))
            new,old=Corpus(n,None,"",encode,256),Corpus(r,None,"",encode,256,True)
            rng=random.Random(11)
            totals=Counter()
            for _ in range(250):
                selected,counts=sample_update(rng,[new],[1],old,60)
                self.assertEqual(counts,[36])
                old_by_idx=Counter(i for s,i in selected if s is old)
                self.assertEqual(old_by_idx,Counter({i:4 for i in range(6)}))
                new_ids=[i for s,i in selected if s is new]
                totals.update(new_ids)
                for i,j in zip(new_ids[::2],new_ids[1::2]):
                    if i < 3:
                        self.assertNotEqual(i,j)
                        self.assertLess(j,3)
                    else:
                        self.assertGreaterEqual(j,3)
                split=[x for mb in microbatches(selected,42,400) for x in mb]
                self.assertEqual(Counter(split),Counter(selected))
            self.assertTrue(all(abs(v/9000-0.2)<0.02 for v in totals.values()))


class SamplerContract(unittest.TestCase):
    def test_unseen_first_uses_each_row_before_repeating(self):
        def encode(row, enc, prefix):
            size = len(row["messages"][0]["content"]) + 4
            return [0]*(size-1)+[1], [False]*(size-1)+[True]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/"new.jsonl"
            rows = [row(f"题{i}") for i in range(10)]
            path.write_text("\n".join(json.dumps(r) for r in rows)+"\n", encoding="utf-8")
            corpus = Corpus(path, None, "", encode, 256)
            sampler = UnseenFirstSampler(corpus, random.Random(7))
            seen = [i for _ in range(5) for i in sampler.pair()]
            self.assertEqual(len(seen), 10)
            self.assertEqual(set(seen), set(range(10)))

    def test_quota_counts_are_exact(self):
        schedule = quota_counts(5, 4, 6)
        self.assertEqual([sum(c) for c in schedule], [4]*5)
        self.assertEqual([c[0] for c in schedule], [2, 1, 1, 1, 1])
        self.assertEqual(sum(c[0] for c in schedule), 6)

    def test_replay_cap_weights(self):
        self.assertEqual(parse_replay_cap_weights("chat=2,cot=2"),
                         {"chat": 2.0, "cot": 2.0})
        with self.assertRaises(ValueError):
            parse_replay_cap_weights("unknown=2")
        with self.assertRaises(ValueError):
            parse_replay_cap_weights("chat=0")

    def test_multi_source_quota_is_exact(self):
        schedule = quota_counts_multi(5, 4, [10, 5, 5], random.Random(3))
        self.assertEqual([sum(row) for row in schedule], [4] * 5)
        self.assertEqual([sum(row[i] for row in schedule) for i in range(3)], [10, 5, 5])


@unittest.skipUnless(torch, "requires CPU PyTorch and numpy")
class GradientContract(unittest.TestCase):
    def test_accumulated_update_and_checkpoint(self):
        sys.path.insert(0,str(TOOLS))
        import torch_gpt as tg
        import torch_train as tt
        torch.set_num_threads(1)
        with tempfile.TemporaryDirectory() as td:
            td=Path(td)
            n,r=fixture(td)
            persona={"name":"甲","city":"乙","grade":"丙","father":"丁"}
            prefix=tt.PREFIX.format(**persona)
            p=td/"persona.json"
            p.write_text(json.dumps(persona),encoding="utf-8")
            vocab="".join(sorted(set(prefix+"问：答：好甲乙丙丁\n")))
            enc=tg.Encoder(vocab)
            cfg={"dim":8,"layers":1,"heads":2,"context":128,"vocab_size":enc.size()}
            src=Corpus(n,enc,prefix,tt.encode_row,128)
            torch.manual_seed(42)
            model=tg.GPT(cfg).double()
            samples=[(src,i) for i in range(len(src))]
            loss_sum(torch,model,samples,"cpu",tg.EOS).backward()
            reference=[p.grad.clone() for p in model.parameters()]
            model.zero_grad(set_to_none=True)
            for mb in microbatches(samples,64,2048):
                loss_sum(torch,model,mb,"cpu",tg.EOS).backward()
            self.assertLess(max((p.grad-x).abs().max().item() for p,x in zip(model.parameters(),reference)),1e-6)
            init=td/"init.json"
            tg.write_checkpoint(str(init),cfg,vocab,model.flat())
            out=td/"candidate"
            cmd=[sys.executable,str(ROOT/"scripts/train_binding_course.py"),"--tools",str(TOOLS),
                 "--init",str(init),"--persona",str(p),"--new",str(n),"--replay",str(r),"--out-dir",str(out),
                 "--steps","2","--batch","30","--save-every","1","--log-every","1","--cpu-threads","1",
                 "--device","cpu","--token-budget","128"]
            result=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace")
            self.assertEqual(result.returncode,0,result.stderr)
            meta=json.loads((out/"run.json").read_text(encoding="utf-8"))
            self.assertFalse(meta["deployment"])
            self.assertEqual(meta["steps_done"],2)
            self.assertEqual(meta["new_rows_consumed"],[36])
            self.assertEqual(meta["source_count"],1)
            self.assertIn("new_unique_ids",meta)
            self.assertEqual(len(meta["new_unique_ids"]),len(meta["new_seen_counts"]))
            self.assertEqual(sum(meta["new_seen_counts"].values()),sum(meta["new_rows_consumed"]))
            self.assertIn("new0",meta["loss_by_source"])
            self.assertIn("replay",meta["loss_by_source"])
            self.assertIn("new",meta["loss_by_capability"])
            self.assertTrue(set(CAPS) <= set(meta["loss_by_capability"]))
            self.assertTrue(result.stdout.strip().splitlines()[-1].startswith("finished_at="))
            self.assertTrue((out/"candidate.step1.json.meta.json").exists())
            cfg2,v2,w2=tg.read_checkpoint(out/"candidate.json")
            self.assertEqual((cfg2,v2),(cfg,vocab))
            self.assertNotEqual(w2,model.flat())


if __name__ == "__main__":
    unittest.main()

