"""Check real first-visit membership, scoring, partial attempts and refusal of changed completed output."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import diverse_dag_gate_panels as gate


ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data/reasoning-diagnostics"
ARGS=SimpleNamespace(dag_course=DATA/"diverse-dag-twohop-visits-v1",dag_original=DATA/"diverse-dag-twohop-v1",
                     dag_screened=DATA/"diverse-dag-twohop-screened-open-v1",dag_neighborhood=ROOT/"out/diverse-dag-inventory-20261202-v1/local-overlap.json",
                     persona=ROOT/"out/depth-course-direction-20261202-v1/release/extracted/persona.json",a=ROOT,device="cpu",eval_batch=12,cpu_threads=1)


class Panels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panels,cls.seen=gate.registry(ARGS)

    def test_true_counts(self):
        counts=[(t,len(rs),len(meta)) for t,(_,rs,meta) in self.panels.items()]
        self.assertEqual(counts,list(zip(gate.TAGS,(3456,648,648),(288,54,54))))
        fit=self.panels[gate.TAGS[0]][2]
        self.assertEqual([sum(v[2]<=i for v in fit.values()) for i in (0,256,1000,3000,6000)],[0,256,288,288,288])
        for tag in gate.TAGS[1:]:
            m=self.panels[tag][2]
            self.assertEqual(sum(v[0] in self.seen for v in m.values()),27)

    def test_regenerate_then_refuse_corrupt_cached_raw(self):
        import torch
        sys.path.insert(0,str(ROOT/"tools"))
        import torch_gpt as tg,torch_train as tt
        torch.manual_seed(17)
        with TemporaryDirectory() as td:
            work=Path(td);panels={};alphabet={"是","否","无","法","确","定","。","\n","问","答","案","："}
            alphabet.update(tt.PREFIX.format(**gate.read(ARGS.persona)))
            for tag,(_,rows,m) in self.panels.items():
                if tag==gate.TAGS[0]:
                    first=next(k for k,v in m.items() if v[2]==1)
                    later=next(k for k,v in m.items() if v[2]>1)
                else:
                    first=next(k for k,v in m.items() if v[0] in self.seen)
                    later=next(k for k,v in m.items() if v[0] not in self.seen)
                sample=[r for r in rows if r["scene"] in (first,later)]
                file=work/(tag+".jsonl")
                file.write_bytes(b"".join((json.dumps(r,ensure_ascii=False)+"\n").encode() for r in sample))
                for r in sample:alphabet.update(r["question"])
                panels[tag]=(file,sample,{k:m[k] for k in (first,later)})
            vocab="".join(sorted(alphabet));cfg=dict(dim=8,layers=1,heads=2,context=1024,vocab_size=len(vocab)+2)
            model=work/"tiny.json";tg.write_checkpoint(str(model),cfg,vocab,tg.GPT(cfg).flat())
            dst=work/"gate";partial=dst/gate.TAGS[0]/"attempt-1";partial.mkdir(parents=True)
            (partial/"raw.jsonl").write_text("incomplete prior attempt")
            with patch.object(gate,"registry",return_value=(panels,self.seen)):
                got=gate.score_panels(ARGS,1,model,gate.sha(model),dst)
                self.assertTrue((partial/"raw.jsonl").exists())
                self.assertEqual(gate.read(dst/gate.TAGS[0]/"completed.json")["attempt"],"attempt-2")
                self.assertEqual(got[gate.TAGS[0]]["groups"]["consumed_first_visit"]["rows"],12)
                self.assertEqual(got[gate.TAGS[0]]["groups"]["not_yet_consumed"]["rows"],12)
                for tag in gate.TAGS[1:]:
                    self.assertEqual(got[tag]["groups"]["local_neighborhood_seen"]["rows"],12)
                    self.assertEqual(got[tag]["groups"]["local_neighborhood_new"]["rows"],12)
                with patch.object(tg,"read_checkpoint",side_effect=AssertionError("unnecessary inference")):
                    self.assertEqual(got,gate.score_panels(ARGS,1,model,gate.sha(model),dst))
                with self.assertRaisesRegex(ValueError,"identity"):
                    gate.score_panels(ARGS,2,model,gate.sha(model),dst)
                with (dst/gate.TAGS[0]/"attempt-2/raw.jsonl").open("ab") as f:f.write(b" ")
                with self.assertRaisesRegex(ValueError,"invalid receipt"):
                    gate.score_panels(ARGS,1,model,gate.sha(model),dst)


if __name__=="__main__":unittest.main()
