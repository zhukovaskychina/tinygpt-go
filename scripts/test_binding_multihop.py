import copy
import math
import unittest
from pathlib import Path

from prepare_binding_multihop import audit_scene, make_view
from eval_binding_multihop import measure_chunk, summarize

try:
    import torch
except ImportError:
    torch = None


class BindingCases(unittest.TestCase):
    def test_counterfactual_changes_one_edge_and_unknown_queries_present(self):
        names = ["阿云","阿云山","白金","河雨","江白","青禾"]
        renamed = ["美山","美山谷","星云","风路","东南","东西"]
        rows = [r for view,ns in (("base",names),("rename",renamed))
                for r in make_view("scene",view,"proper-prefix",2,ns,[2,1,0,3],0,True)]
        class Pool:
            allowed = set(names + renamed)
        self.assertEqual(audit_scene(rows,Pool()),Pool.allowed)
        flipped = [r for r in rows if r["slot"] == "flip"][0]
        self.assertEqual(flipped["answer"],"无法确定")
        corrupt = copy.deepcopy(rows)
        cf_index = rows.index(flipped)
        corrupt[cf_index]["question"] = rows[0]["question"]
        corrupt[cf_index]["messages"][0]["content"] = corrupt[cf_index]["question"]
        with self.assertRaises(ValueError):
            audit_scene(corrupt,Pool())


@unittest.skipUnless(torch, "requires CPU PyTorch")
class DecodeContract(unittest.TestCase):
    def test_exact_without_terminator_is_truncated_and_ce_is_conditioned(self):
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
        import torch_gpt as tg
        enc = tg.Encoder(list("答案：是否无法确定。\n问甲乙"))
        target = enc.encode("答案：是。")
        prompts = [enc.encode("甲"),enc.encode("乙")]
        # Both produce identical answer content. Their true stops differ.
        class Oracle:
            def __call__(self,ids,positions=None,pad_mask=None):
                out=torch.zeros((*ids.shape,enc.size()))
                for i,seq in enumerate(ids.tolist()):
                    start=next(j for j,t in enumerate(seq) if t in [p[0] for p in prompts])
                    stop=enc.encode("\n")[0] if seq[start]==prompts[0][0] else tg.EOS
                    tokens=target+[stop,tg.EOS]
                    for pos in range(start,len(seq)):
                        out[i,pos,tokens[min(pos-start,len(tokens)-1)]]=3
                return out
        rows=[{"id":s,"group":"g","view":v,"slot":"label","style":"plain","hops":2,"question":s,"answer":"是",
               "messages":[{"role":"user","content":s},{"role":"assistant","content":"答案：是。"}]}
              for s,v in (("甲","base"),("乙","rename"))]
        scored=measure_chunk(torch,tg,Oracle(),enc,prompts,rows,8,"cpu")
        self.assertEqual([r["finish_reason"] for r in scored],["newline","eos"])
        self.assertTrue(all(r["correct"] for r in scored))
        self.assertAlmostEqual(scored[0]["three_class_ce"],math.log1p(2*math.exp(-3)),places=6)
        truncated=measure_chunk(torch,tg,Oracle(),enc,prompts,rows,len(target),"cpu")
        self.assertTrue(all(r["format_ok"] and not r["correct"] and r["finish_reason"]=="length" for r in truncated))
        self.assertEqual(summarize(scored,"paired")["groups"]["all/both_views"]["correct"],1)
        self.assertEqual(summarize(truncated,"paired")["groups"]["all/both_views"]["correct"],0)


if __name__ == "__main__":
    unittest.main()

