import math
import sys
import unittest
from pathlib import Path

import numpy as np
import torch

import probe_name_attention as probe

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import torch_gpt as tg
import torch_train as training


class NameAttentionTest(unittest.TestCase):
    def test_uniform_and_peaked_attention_with_future_and_nonentity_distractors(self):
        # Two heads and two queries: head 0 is uniform, head 1 favors the last
        # VISIBLE position. A very large key in the future must not win.
        q=torch.ones(1,6,2,1)
        k=torch.zeros_like(q)
        k[0,:,1,0]=torch.tensor([0,1,2,3,4,200])
        mask=torch.triu(torch.full((6,6),float("-inf")),1)
        ent=torch.tensor([[0,1,1,0,0,0],[0,1,1,0,0,0]],dtype=torch.bool)
        gold=torch.tensor([[0,1,0,0,0,0],[0,0,1,0,0,0]],dtype=torch.bool)
        got=probe.head_readout(q,k,mask,torch.tensor([0,0]),torch.tensor([3,4]),ent,gold,1)
        np.testing.assert_allclose(got["full_mass"][:,0],[1/4,1/5])
        np.testing.assert_allclose(got["entity_mass"][:,0],[1/2,1/2])
        np.testing.assert_allclose(got["all_entity_mass_in_full"][:,0],[2/4,2/5])
        np.testing.assert_allclose(got["full_mass"][:,1],
            [math.exp(1)/sum(math.exp(j) for j in range(4)),math.exp(2)/sum(math.exp(j) for j in range(5))])
        self.assertEqual(got["full_top_position"].tolist(),[[0,3],[0,4]])
        self.assertEqual(got["entity_top_position"].tolist(),[[1,2],[1,2]])

    def test_geometry_and_logits_independent_of_observation(self):
        q="【抽取】林青比林青石大。林青比白石小。第一条比较的左边是谁？"
        prefix="人物林青。\n"
        a="林青"
        r=dict(id="a",scene="s",kind="left",profile="test",task="binding",split="train",question=q,answer=a,
               messages=[{"role":"user","content":q},{"role":"assistant","content":"答案：林青。"}])
        vocab="".join(sorted(set(prefix+q+"问：\n答：答案：林青。")))
        enc=tg.Encoder(vocab)
        ids,entries=probe.geometry(r,enc,prefix,training.encode_row)
        self.assertEqual(entries[0]["whole_gold_starts"],[1+len(prefix+"问：【抽取】"),1+len(prefix+"问：【抽取】林青比林青石大。")])
        self.assertEqual(entries[0]["literal_occurrences_in_question"],3)
        self.assertEqual(entries[1]["query_position"],len(prefix+"问："+q+"\n答：答案：林"))
        self.assertEqual(enc.decode([ids[entries[1]["query_position"]]]),"林")
        self.assertEqual(len(entries[0]["same_char_wrong_source_keys"]),1)
        torch.manual_seed(5)
        model=tg.GPT(dict(dim=8,layers=2,heads=2,context=128,vocab_size=enc.size())).eval()
        with torch.inference_mode():
            expected=model(torch.tensor([ids]))[0,[e["query_position"] for e in entries]]
            batch,heads=probe.measure(model,tg,enc,[(ids,entries)],"cpu")
            again=model(torch.tensor([ids]))[0,[e["query_position"] for e in entries]]
        self.assertTrue(torch.equal(expected,again))
        ce=torch.nn.functional.cross_entropy(expected,torch.tensor(enc.encode(a)),reduction="none")
        np.testing.assert_allclose([r["gold_ce"] for r in batch], ce)
        self.assertEqual(heads["full_mass"].shape,(2,2,2))
        self.assertTrue((heads["full_mass"]<=heads["entity_mass"]+1e-6).all())
        np.testing.assert_allclose(heads["full_mass"],heads["entity_mass"]*heads["all_entity_mass_in_full"],rtol=1e-5)


if __name__=="__main__":
    unittest.main()
