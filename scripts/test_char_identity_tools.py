"""Validate C-v2 quotas, deterministic trajectories and a CPU optimizer/checkpoint roundtrip."""
from collections import Counter
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from test_train_binding_course import fixture, row, torch
from train_char_identity_tools import CAPS, TOOL_FAMILIES, SupplementSampler, sample_update
from freeze_char_tool_supplement import canonical


ROOT=Path(__file__).resolve().parents[1]


class SamplerTests(unittest.TestCase):
    def test_normalized_trajectory(self):
        a=[dict(role="user",content="【工具】计算 2＋3"),dict(role="assistant",content='调用：{"name":"x","arguments":{"b":3,"a":2}}')]
        b=[dict(role="user",content="计算2+3"),dict(role="assistant",content='调用: {"arguments":{"a":2,"b":3},"name":"x"}')]
        self.assertEqual(canonical(a),canonical(b))
        b[1]["content"]=b[1]["content"].replace('3','4')
        self.assertNotEqual(canonical(a),canonical(b))

    def test_all_10000_draws(self):
        path=ROOT/"data/multihop-six-replay/tool-supplement-v1/supplement.jsonl"
        class New:
            def pair(self,rng):
                return rng.sample(range(50),2)
        class Old:
            by_cap={c:[i] for i,c in enumerate(CAPS)}
        sources=[New() for _ in range(8)];old=Old();extra=object()
        def sequence():
            sampler=SupplementSampler(path,42);rng=random.Random(42);cells=Counter();row_counts=Counter()
            import hashlib
            h=hashlib.sha256()
            for _ in range(10000):
                out,n,bonus=sample_update(rng,sources,[45,25,5,5,8,6,2,4],old,extra,sampler)
                self.assertEqual(sum(n),66)
                self.assertEqual(Counter(i for s,i in out if s is old),{i:8 for i in range(6)})
                self.assertEqual([key[0] for key,i in bonus],list(TOOL_FAMILIES))
                self.assertEqual(len(out),120)
                cells.update(key for key,i in bonus);row_counts.update(i for key,i in bonus)
                h.update(repr((n,bonus)).encode())
            self.assertEqual(len(row_counts),sum(len(v) for v in sampler.rows.values()))
            for fam in TOOL_FAMILIES:
                counts=[cells[k] for k in sampler.cells[fam]]
                self.assertEqual(sum(counts),10000);self.assertLessEqual(max(counts)-min(counts),1)
            return h.hexdigest()
        self.assertEqual(sequence(),sequence())

    @unittest.skipIf(torch is None,"CPU torch required")
    def test_cpu_training_and_checkpoints(self):
        sys.path.insert(0,str(ROOT/"tools"))
        import torch_gpt as tg
        import torch_train as tt
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);new,rep=fixture(d);supp=d/"bonus.jsonl"
            supp.write_text("\n".join(json.dumps(row("甲",capability="tools",tool_family=k,tool_cell=k+"/fixture"))
                                     for k in TOOL_FAMILIES)+"\n",encoding="utf-8")
            persona={"name":"甲","grade":"乙","city":"丙","father":"丁"}
            pp=d/"p.json";pp.write_text(json.dumps(persona),encoding="utf-8")
            vocab="".join(sorted(set(tt.PREFIX.format(**persona)+"问：答：甲乙丙丁好\n")))
            cfg={"dim":8,"layers":1,"heads":2,"context":128,"vocab_size":tg.Encoder(vocab).size()}
            torch.manual_seed(42);model=tg.GPT(cfg)
            init=d/"init.json";tg.write_checkpoint(str(init),cfg,vocab,model.flat())
            out=d/"train"
            cmd=[sys.executable,str(ROOT/"scripts/train_char_identity_tools.py"),"--init",str(init),"--tools",str(ROOT/"tools"),
                 "--persona",str(pp),"--tool-supplement",str(supp),"--replay",str(rep),"--out-dir",str(out),
                 "--steps","2","--batch","120","--save-every","1","--log-every","1","--device","cpu",
                 "--cpu-threads","1","--weights","45,25,5,5,8,6,2,4"]
            for _ in range(8):cmd+=["--new",str(new)]
            proc=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace")
            self.assertEqual(proc.returncode,0,proc.stderr)
            for name,steps in (("candidate.step1.json",1),("candidate.json",2)):
                r=json.loads((out/(name+".meta.json")).read_bytes())
                self.assertEqual(sum(r["new_rows_consumed"]),66*steps)
                self.assertEqual(r["total_tool_rows_consumed"],14*steps)
                self.assertEqual(r["total_replay_rows_consumed"],54*steps)
                self.assertEqual(set(r["supplement_rows_consumed_by_cell"].values()),{steps})
                self.assertEqual(r["effective_supplement_epochs"],steps)
                self.assertEqual(tg.read_checkpoint(out/name)[0],cfg)
            self.assertIn("new=66 replay=54 six_caps=48 tool_supplement=6 total_tools=14",proc.stdout)

            from chat_arithmetic_replay_plan import freeze, sha
            base_turn = row("1加2？", "1加2等于3。", capability="chat")
            follow = row("再加2呢？", "3加2等于5。")
            correction = row("不对，是2加2。", "抱歉，2加2等于4。")
            extra = [dict(base_turn, messages=base_turn["messages"]+q["messages"])
                     for q in (follow, correction)]
            with rep.open("a", encoding="utf-8") as f:
                for entry in extra:
                    f.write(json.dumps(entry, ensure_ascii=False)+"\n")
            plan = d/"chat-plan"
            freeze(rep, sha(rep), plan)
            text = "".join(m["content"] for entry in extra for m in entry["messages"])
            new_vocab = "".join(sorted(set(vocab+text)))
            cfg["vocab_size"] = tg.Encoder(new_vocab).size()
            tg.write_checkpoint(str(init), cfg, new_vocab, tg.GPT(cfg).flat())
            target_out = d/"targeted"
            cmd[cmd.index("--out-dir")+1] = str(target_out)
            cmd[cmd.index("--steps")+1] = "3"
            cmd.extend(["--chat-replay-plan", str(plan)])
            proc = subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace")
            self.assertEqual(proc.returncode,0,proc.stderr)
            final = json.loads((target_out/"run.json").read_bytes())
            self.assertEqual(final["targeted_chat_draws"], {"history":2,"correction":1})
            self.assertEqual(final["total_replay_rows_consumed"],162)
            self.assertEqual(final["inputs"]["chat_indices"]["sha256"],sha(plan/"indices.json"))


if __name__=="__main__":
    unittest.main()
