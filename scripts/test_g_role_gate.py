"""Prove synchronous stop and optimizer/RNG continuity on a small ordinary CPU GPT."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from chat_arithmetic_replay_plan import freeze,sha
from freeze_g_role_gate import gated_trainer
from test_train_binding_course import fixture,row,torch
from train_char_identity_tools import TOOL_FAMILIES
import train_char_identity_tools as original
import run_char_identity_continuation as base

ROOT=Path(__file__).resolve().parents[1]
WEIGHTS=[60,8,10,2,4,2,2,1,1,3,3,2,2]


class GateTests(unittest.TestCase):
    def test_strictly_more_than_five(self):
        refs={k:{"cases":100,"cases_correct":80} for k in base.ABILITIES}
        cand={**refs,"chat":{"cases":100,"cases_correct":75},"tools":{"cases":100,"cases_correct":74}}
        self.assertEqual(base.matrix_gate(refs,cand)["regressions_over_five_points"],["tools"])

    @unittest.skipIf(torch is None,"CPU torch needed")
    def test_gate_report_from_panel_schemas(self):
        release=ROOT/"out/single-fact-role-gate-20261202-v2"
        if not release.exists():self.skipTest("frozen G package not present")
        sys.path.insert(0,str(release))
        spec=importlib.util.spec_from_file_location("g_release_for_test",release/"run_g_role_gate.py")
        g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
        lock=base.read(release/"g-lock.json");specs=lock["source_spec"]
        ev=ROOT/"out/reasoning-expansion/clean-goal-20261201"
        n=2000;model=release/"g-lock.json";h=base.digest(model);old={}
        for i,(_,ref,_,_) in enumerate(specs):
            group,key=ref.split("/",1);old[f"new{i}"]={"sha256":lock["external"][group][key]}
        for k,group,key in (("chat_indices","engine","indices.json"),("chat_plan_lock","engine","lock.json"),("chat_sampler","engine","chat_arithmetic_replay_plan.py"),
                            ("replay","a","replay/public-info-proof-v2.jsonl"),("tool_supplement","c","supplement.jsonl"),("torch_train","a","tools/torch_train.py"),
                            ("torch_gpt","a","tools/torch_gpt.py")):old[k]={"sha256":lock["external"][group][key]}
        old.update(init={"sha256":"parent"},trainer={"sha256":lock["local_files"]["g_role_trainer.py"]},persona={"sha256":lock["persona_sha256"]})
        counts=[66*n*r[2]//100 for r in specs];sizes=[r[3] for r in specs];weights=[r[2] for r in specs]
        rec=dict(steps_done=n,source_weights=weights,checkpoint_sha256=h,new_rows=sizes,new_rows_consumed=counts,steps=6000,batch=120,
                 deployment=False,seed=42,lr=.0001,log_every=250,save_every=1000,replay_rows_per_cap_per_update=8,supplement_rows_consumed=6*n,
                 total_tool_rows_consumed=14*n,total_replay_rows_consumed=54*n,inputs=old,effective_new_epochs=[k/v for k,v in zip(counts,sizes)],
                 targeted_chat_draws={"history":1334,"correction":666},supplement_rows_consumed_by_cell={f:n for f in TOOL_FAMILIES},
                 replay_counts=dict.fromkeys(base.ABILITIES,4000),effective_supplement_epochs=6*n/1634)
        registry={"parent":{"checkpoint_sha256":"parent","matrix":lock["six_references"]["A"]["matrix"],"bridge":lock["C2k_bridge"]}}
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)
            a=SimpleNamespace(**dict.fromkeys(("role","bridge","matched","rewire","out","persona"),d),a=ev,eval_batch=32)
            base.save(d/"inputs.json",registry);visited=[]
            def panel(_,name,cmd,path,required):
                self.assertEqual(cmd[cmd.index("--model")+1],model);visited.append(name)
                if name=="matrix":return ev/"foundation-10k-final/raw/binding-foundation/final-matrix"
                dest=path/name;dest.mkdir()
                if name=="one-fact":
                    base.save(dest/"inputs.json",{"model_sha256":h})
                    for s,pairs in zip(g.SPLITS,(384,120,120)):
                        slots={k:{"strict_exact_plus_stop":{"n":24*pairs}} for k in ("all","larger","smaller","left","right","copy_left","copy_right")}
                        groups=dict.fromkeys(("role-all8","single-char-flip-both-orders/larger","single-char-flip-both-orders/smaller"),{"n":pairs})
                        base.save(dest/(s+".summary.json"),{"pairs":pairs,"rows":slots,"whole_entity_pairs":groups})
                else:
                    if name=="matched-name":target=ev/"char-6k-roles-rewire/C6k/matched"
                    elif name=="rewire-h2":target=ev/"char-6k-roles-rewire/C6k/rewire"
                    elif name=="bridge-degree600":target=ROOT/"out/entity-bridge-v2-20261202/A-degree-dev"
                    else:target=ev/"bridge-training-audit-20261202/F/step-2000/evaluations/step-2000/dev/attempt-1"
                    inputs=base.read(target/"inputs.json");key=inputs.get("sha256",inputs);key["model"]=h;base.save(dest/"inputs.json",inputs)
                    base.save(dest/"summary.json",base.read(target/"summary.json"))
                return dest
            with patch.object(g,"job",panel):
                self.assertIn("run1/tools",g.evaluate(a,lock,registry,n,model,rec))
            self.assertEqual(visited,["matrix","one-fact","matched-name","rewire-h2","bridge-one","bridge-degree600"])
            result=base.read(d/"evaluations/step-2000/report.json")
            self.assertEqual(result["checkpoint_sha256"],h)
            self.assertEqual(result["bridge_stability"]["actual_out_of_100"]["one_roles"],85)

    @unittest.skipIf(torch is None,"CPU torch needed")
    def test_continuity_and_stop(self):
        sys.path.insert(0,str(ROOT/"tools"))
        import torch_gpt as tg
        import torch_train as tt
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp);source,replay=fixture(d)
            module=d/"g_role_trainer.py";module.write_bytes(gated_trainer(Path(original.__file__).read_bytes()))
            spec=importlib.util.spec_from_file_location("g_fixture_trainer",module)
            engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
            base_turn=row("1加2？","1加2等于3。",capability="chat")
            more=[dict(base_turn,messages=base_turn["messages"]+row(q,a)["messages"]) for q,a in
                  (("再加2呢？","3加2等于5。"),("不对，是2加2。","抱歉，2加2等于4。"))]
            with replay.open("a",encoding="utf8") as f:
                for r in more:f.write(json.dumps(r,ensure_ascii=False)+"\n")
            p=d/"persona.json";persona={"name":"甲","grade":"乙","city":"丙","father":"丁"};p.write_text(json.dumps(persona))
            vocab="".join(sorted(set(tt.PREFIX.format(**persona)+"问：答：好甲乙丙丁\n"+"".join(m["content"] for r in more for m in r["messages"]))))
            cfg={"dim":8,"layers":1,"heads":2,"context":128,"vocab_size":tg.Encoder(vocab).size()}
            init=d/"init.json";torch.manual_seed(2026);tg.write_checkpoint(str(init),cfg,vocab,tg.GPT(cfg).flat())
            extra=d/"supplement.jsonl";extra.write_text("\n".join(json.dumps(row("甲",capability="tools",tool_family=k,tool_cell=k)) for k in TOOL_FAMILIES)+"\n")
            chat=d/"plan";freeze(replay,sha(replay),chat)
            args=["test","--init",init,"--tools",ROOT/"tools","--persona",p,"--replay",replay,"--tool-supplement",extra,
                  "--chat-replay-plan",chat,"--device","cpu","--cpu-threads",1,"--batch",120,"--steps",3,
                  "--log-every",1,"--save-every",1,"--seed",42,"--lr",.0001,"--weights",",".join(map(str,WEIGHTS))]
            for _ in WEIGHTS:args.extend(["--new",source])
            def run(arm,callback):
                folder=d/arm
                with patch.object(sys,"argv",list(map(str,[*args,"--out-dir",folder]))):
                    if callback is None:original.main()
                    else:engine.main(checkpoint_gate=callback)
                return folder,json.loads((folder/"run.json").read_bytes())
            plain,raw=run("ordinary",None);visits=[]
            def observe(n,model,rec):
                self.assertEqual(sha(model),rec["checkpoint_sha256"])
                self.assertTrue(Path(str(model)+".meta.json").exists());visits.append(n);return []
            good,got=run("permitted",observe)
            self.assertEqual(visits,[1,2,3])
            self.assertEqual(sha(plain/"candidate.json"),sha(good/"candidate.json"))
            for k in ("final_loss","new_rows_consumed","effective_new_epochs","targeted_chat_draws","total_tool_rows_consumed"):
                self.assertEqual(raw[k],got[k])
            stopped,bad=run("stopped",lambda n,p,r:["run1/tools"] if n==2 else [])
            self.assertEqual((bad["status"],bad["steps_done"],bad["gate_failures"]),("gate-stopped",2,["run1/tools"]))
            self.assertTrue(bad["stopped_at"])
            self.assertEqual(bad["checkpoint_sha256"],sha(good/"candidate.step2.json"))
            self.assertFalse((stopped/"candidate.json").exists())


if __name__=="__main__":unittest.main()
