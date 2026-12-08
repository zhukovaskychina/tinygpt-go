import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

from eval_binding_multihop import SLOTS, load_rows, sha
from summarize_multihop_cohort import run


class FrozenRawCohort(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)

    def fixture(self, pack):
        groups = ["held-2hop-0001", "held-2hop-0002"]
        cases = []
        for depth, group in enumerate(groups, 1):
            for view in ("base", "rename"):
                for slot in (sorted(SLOTS) if pack == "binding" else ["label"]):
                    answer = {"yes":"是", "label":"是", "unknown":"无法确定", "no":"否", "flip":"否"}.get(slot, "李华")
                    q = f"{group}/{view}/{slot}？"
                    case = {"id": q, "group": group, "question": q, "answer": answer,
                            "messages":[{"role":"user","content":q},{"role":"assistant","content":f"答案：{answer}。"}]}
                    if pack == "binding":
                        case.update(hops=depth, style="shared-initial", slot=slot, view=view)
                    else:
                        case.update(kind=view)
                    cases.append(case)
        self.cases = self.dir / "cases.jsonl"
        self.cases.write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in cases),encoding="utf8")
        raw = []
        for case in load_rows(self.cases, pack, set(), 0):
            r = {k: v for k,v in case.items() if k != "messages"}
            tri = case["answer"] in ("是","否","无法确定")
            r.update(raw=case["messages"][1]["content"],correct=True,format_ok=True,output_ids=[3],
                     gold_ids=[3,2,1],finish_reason="newline",three_class_pred=case["answer"] if tri else None,
                     three_class_ce=0.21 if tri else None,gold_newline_ce=0.11,gold_eos_after_newline_ce=0.1)
            raw.append(r)
        self.set_raw(raw[::-1])
        (self.dir/"inputs.json").write_text(json.dumps({"pack":pack,"sha256":{"cases":sha(self.cases)},"hops":"","groups_per_cell":0}))
        listing = self.dir/"cohort.txt"
        listing.write_text(groups[0]+"\n")
        registry = self.dir/"registry.json"
        entry = {"sha256":sha(self.cases),"all_groups":2,"clean-only":{"by_style":{"shared-initial" if pack == "binding" else "paired":1},
                 "all_entities_unseen_groups":{"file":listing.name,"sha256":sha(listing),"count":1}}}
        registry.write_text(json.dumps({("binding" if pack == "binding" else "twohop"):entry}))
        args = Namespace(eval_dir=self.dir, cases=self.cases, cohort="clean-only", group_list=None,
                         registry=registry, registry_sha256=sha(registry), group_list_sha256=None, cases_sha256=None)
        return raw, listing, args

    def set_raw(self, rows):
        p=self.dir/"raw.jsonl"
        p.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf8")
        (self.dir/"summary.json").write_text(json.dumps({"raw_sha256":sha(p)}))

    def test_binding_and_paired_match_metrics_and_support(self):
        for pack in ("binding","paired"):
            with self.subTest(pack=pack):
                raw, listing, args = self.fixture(pack)
                # A valid truncation inside only the chosen group.
                raw[0].update(correct=False,finish_reason="length")
                self.set_raw(raw)
                res=run(args)
                expected_rows=14 if pack == "binding" else 2
                self.assertEqual(res["selected_rows"],expected_rows)
                self.assertEqual(res["metrics"]["all_rows"]["strict_exact_and_stop"]["correct"], expected_rows-1)
                self.assertEqual(res["metrics"]["groups"]["all/all14" if pack == "binding" else "all/both_views"]["correct"], 0)
                self.assertEqual(sum(c["selected_groups"] for c in res["support_by_hops_style"]), 1)
                if pack == "binding":
                    self.assertEqual(res["support_by_hops_style"][1]["selected_groups"],0)
                args.cohort=None
                args.group_list=listing
                args.group_list_sha256=sha(listing)
                args.cases_sha256=sha(self.cases)
                self.assertEqual(run(args)["metrics"],res["metrics"])

    def test_rejects_full_raw_omissions_and_corruption_even_outside_cohort(self):
        raw, _, args=self.fixture("binding")
        for invalid, expected in ((raw[:-1],"incomplete raw"),(raw+[raw[-1]],"duplicate raw"),
                                  (raw[:-1]+[dict(raw[-1],slot="wrong")],"disagrees")):
            with self.subTest(expected=expected):
                self.set_raw(invalid)
                with self.assertRaisesRegex(ValueError,expected):
                    run(args)
        self.set_raw(raw)
        (self.dir/"raw.jsonl").write_bytes((self.dir/"raw.jsonl").read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError,"raw SHA256"):
            run(args)

    def test_rejects_changed_inputs_group_list_and_mismatched_groups(self):
        _, listing, args=self.fixture("paired")
        listing.write_text("held-2hop-0002\n")
        with self.assertRaisesRegex(ValueError,"group list SHA256"):
            run(args)
        args.cohort=None
        args.group_list=listing
        args.cases_sha256=sha(self.cases)
        for contents, expected in (("missing\n","missing cohort"),("x\nx\n","duplicate")):
            listing.write_text(contents)
            args.group_list_sha256=sha(listing)
            with self.assertRaisesRegex(ValueError, expected):
                run(args)
        listing.write_text("held-2hop-0001\n")
        args.group_list_sha256=sha(listing)
        self.cases.write_bytes(self.cases.read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError,"cases SHA256"):
            run(args)


if __name__ == "__main__":
    unittest.main()
