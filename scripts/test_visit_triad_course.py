"""Exercise the independent physical remap including restore of native Adam and original logical draws."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import torch
import test_small_anchored_graph as fixture
import train_visit_triad_segment as worker
import visit_triad_course as course
import run_anchored_graph_replay as serial


class VisitNumerics(unittest.TestCase):
    def test_zero_and_physically_reindexed_equal_tokens(self):
        original=fixture.train.fit
        def compare(a,reg,eligible,callback,h,proof):
            rec=original(a,reg,eligible,callback,h,proof)
            base=fixture.c.load_triads(a.triad)
            stream=fixture.c.Stream(base,fixture.k.load_graph(a.graph),42,"triad-only")
            index=object.__new__(course.VisitIndex);index.visits=[]
            actual=[json.loads(line) for line in (a.triad/"train.jsonl").read_bytes().splitlines()]
            physical=[]
            for n in (1,2):
                for sc in stream.draw(n)[1]:
                    ids=[i for rep in fixture.k.REPS for i in sc["representations"][rep]]
                    index.visits.append({"scene":sc["scene"],"step":n,"stage":sc["stage"],"visit":1,
                                         "base_rows":ids,"first_row_0based":len(physical),"rows":12})
                    physical.extend(actual[i] for i in ids)
            data=a.out.parent/"reindexed.jsonl";fixture.fixture.write(data,physical)
            for mode in (0,1):
                args=copy.copy(a);args.rename=mode;args.visit_index=index
                own=copy.deepcopy(reg);own["torch_version"]=str(torch.__version__)
                if mode:own["sources"]["triad"]=str(data);own["source_sha256"]["triad"]=serial.sha(data)
                args.out=a.out.parent/("mapping-"+str(mode));args.out.mkdir()
                (args.out/"inputs.json").write_text(json.dumps(own))
                one=worker.fit(args,own,eligible,h,{},0,1)
                self.assertEqual(one["checkpoint_sha256"],serial.sha(a.out/"train/candidate.step1.json"))
                two=worker.fit(args,own,eligible,h,{},1,2)
                self.assertEqual(rec["checkpoint_sha256"],two["checkpoint_sha256"])
                self.assertEqual(two["teacher_correct_tokens"],rec["teacher_correct_tokens"])
                root=args.out/"train";old=a.out/"train"
                self.assertEqual((root/"logical-draws.bin").read_bytes(),(old/"ordered-draws.bin").read_bytes())
                self.assertEqual((root/"teachers.bin").read_bytes(),(old/"teachers.bin").read_bytes())
                self.assertEqual(two["logical_draw_hashes"],rec["draw_hashes"])
                self.assertEqual(two["draw_hashes"]==rec["draw_hashes"],not mode)
                self.assertTrue((root/"restart-2.receipt.json").is_file())
                if mode:
                    import run_visit_triad_gate as gate
                    gate.restart_interrupted(args,1,serial)
                    self.assertEqual((root/"ordered-draws.bin").stat().st_size,720)
                    self.assertTrue((args.out/"interrupted-workers/after-1-attempt-1/candidate.json").is_file())
                    repeated=worker.fit(args,own,eligible,h,{},1,2)
                    self.assertEqual(repeated["checkpoint_sha256"],rec["checkpoint_sha256"])

            return rec
        with patch.object(fixture.train,"fit",compare):
            fixture.SmallCourse("test_released_two_updates_then_trace_gate").test_released_two_updates_then_trace_gate()

    def test_original_open_and_fit_raw(self):
        import visit_triad_evaluation as ev
        archive=fixture.OUT/"anchored-small-triad-training-audit-20261202-v1/step-3000"
        reading=serial.load(archive/"reading.json")
        for split in ("fit","open"):
            node=archive/f"evaluations/step-3000/small-{split}"
            panel=node/serial.load(node/"completed.json")["attempt"]
            got=ev.aggregate(panel,fixture.SMALL/(split+".jsonl"),reading["weight"])
            old=reading["triad"][split]
            self.assertEqual(got["all12"],[old["all12"]["correct"],120])
            self.assertAlmostEqual(got["fixed_query_above_constant_pp"],old["evidence_sensitive_probability"]["all"]["mean_pp_above_constant"],places=12)
            joined=ev.combine_panels([got,got,got])
            self.assertEqual(joined["all12"],[got["all12"][0]*3,360])
            self.assertAlmostEqual(got["conditional_ce"],joined["conditional_ce"])

    def test_hard_gate_and_partial_17_panels(self):
        from tempfile import TemporaryDirectory
        import visit_triad_evaluation as ev
        with TemporaryDirectory() as tmp, ev.extra_members():
            gate=Path(tmp);identity={"step":256,"checkpoint_sha256":"real","input_lock_sha256":"lock"};exposure={"rows":36864}
            serial.save(gate/"identity.json",identity);serial.save(gate/"exposure.json",exposure)
            raw={}
            for p in sorted(ev.ALL):
                attempt=gate/p/"attempt-1";attempt.mkdir(parents=True)
                outputs={}
                for k in serial.required_members(p):
                    q=attempt/k;q.parent.mkdir(parents=True,exist_ok=True);q.write_text(k)
                    outputs[k]=serial.sha(q)
                serial.save(gate/p/"completed.json",{"attempt":attempt.name,"outputs":outputs})
                if p in ev.EXTRA:raw[p]={"native_raw_sha256":outputs["raw.jsonl"]}
            core={**identity,"hard_failures":["matrix/tools"]}
            serial.save(gate/"report.json",core);serial.save(gate/"small-graph-report.json",{"step":256})
            stamp={"identity":identity,"k_report_sha256":serial.sha(gate/"report.json"),"small_report_sha256":serial.sha(gate/"small-graph-report.json"),
                   "finished_at":"2026-12-02","deployment":False,"exposure":exposure,"hard_failures":core["hard_failures"],
                   "panels":raw,"raw_receipts":{k:serial.sha(gate/k/"completed.json") for k in ev.ALL}}
            serial.save(gate/"visit-gate.json",stamp)
            self.assertEqual(set(ev.checked_attempt(gate,identity,exposure,True)),ev.ALL)
            (gate/"visit-gate.json").write_text(json.dumps({**stamp,"hard_failures":[]}))
            with self.assertRaisesRegex(ValueError,"decisions differ"):ev.checked_attempt(gate,identity,exposure,True)
            # An interrupted extra panel without a completed receipt is never reused.
            (gate/"original-alias-2/completed.json").rename(gate/"original-alias-2/incomplete.json")
            self.assertEqual(len(ev.checked_attempt(gate,identity,exposure)),16)
            with self.assertRaisesRegex(ValueError,"incomplete registered gate"):ev.checked_attempt(gate,identity,exposure,True)


if __name__=="__main__":unittest.main()
