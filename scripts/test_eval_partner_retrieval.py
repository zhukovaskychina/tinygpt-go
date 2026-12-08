import hashlib
import json
import random
import tempfile
import unittest
from pathlib import Path

from eval_partner_retrieval import check_scene, select_scenes, summarize
from prepare_partner_binding import VOCAB, emit_scene


class FixedPool:
    def sample(self, rng, _profile):
        return rng.sample(["春花","秋月","青山","绿水","东风","西雨","南云","北星","晴空","红叶"],8)


class PartnerEval(unittest.TestCase):
    def cases(self, n):
        vocab = set(VOCAB.read_text(encoding="utf-8-sig"))
        rng = random.Random(8)
        return [list(emit_scene(i, "dev", rng, FixedPool(), vocab)) for i in range(n)]

    def test_frozen_seed_selects_whole_scenes_and_rejects_broken_input(self):
        scenes = self.cases(4)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"dev.jsonl"
            def write(data):
                blob = "".join(json.dumps(r, ensure_ascii=False)+"\n" for group in data for r in group).encode()
                path.write_bytes(blob)
                return {"sha256": hashlib.sha256(blob).hexdigest(), "scenes":len(data),"rows":sum(map(len,data))}
            meta = write(scenes)
            a = list(select_scenes(path,"dev",2,42,meta))
            self.assertEqual(len(a),84)
            self.assertEqual(a,list(select_scenes(path,"dev",2,42,meta)))
            meta = write(scenes[::-1])
            self.assertEqual(a,list(select_scenes(path,"dev",2,42,meta)))
            scenes[-1].pop()
            meta = write(scenes)
            with self.assertRaisesRegex(ValueError, "incomplete"):
                list(select_scenes(path,"dev",2,42,meta))

    def test_counterfactual_credit_needs_both_answers_and_tracks_abstentions(self):
        scene, = self.cases(1)
        check_scene(scene[0]["scene"],scene)
        for r in scene:
            r.update(correct=True,format_ok=True,answer_token_ce=[0.1],finish_reason="eos",raw=r["messages"][1]["content"])
        r = next(r for r in scene if r["kind"]=="flip" and r["prompt_style"]=="plain" and
                 r["group"].endswith("q0-plain"))
        r.update(correct=False,finish_reason="length")
        out = summarize(scene)
        self.assertEqual(out["all"]["strict_exact_and_stop"]["correct"],41)
        self.assertEqual(out["all"]["strict_format"]["correct"],42)
        self.assertEqual(out["all"]["finish_reasons"]["length"],1)
        self.assertEqual(out["strict_output_by_state"]["missing-direction"]["invalid_or_no_stop"],1)
        self.assertEqual(out["all_three_variants"]["correct"],13)
        self.assertEqual(out["all_scene_rows"]["plain"]["correct"],0)
        self.assertEqual(out["all_scene_rows"]["tagged"]["correct"],1)
        self.assertEqual(out["all_scene_rows"]["both"]["correct"],0)
        flip = out["base_and_changed_or_stable_variant"]["flip/changed"]
        self.assertEqual(flip["correct"], flip["n"] - 1)
        for state in ("unique","missing-direction","anchor-absent","ambiguous"):
            self.assertIn("state="+state,out["rows_by"])
        with self.assertRaisesRegex(ValueError,"duplicate"):
            summarize(scene+[scene[-1]])
        with self.assertRaisesRegex(ValueError,"incomplete"):
            summarize(scene[:-1])


if __name__ == "__main__":
    unittest.main()
