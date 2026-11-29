"""Independent checks of observable question text, finite total orders and inherited splits."""
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
from itertools import permutations
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import prepare_size_pair_fields as pair

ROOT = Path("data/reasoning-cohort-balance/v1")
NAMES = set("甲乙丙丁戊己庚辛")


def read_rows(path):
    return list(map(json.loads, path.read_bytes().splitlines()))


def check_render(row):
    # Read the original natural-language user message; ignore the generator's slots.
    matches = re.findall(r"(.)球比(.)球大", row["messages"][0]["content"])
    assert len(matches) == 2
    (g, l), (a, b) = matches
    all_truths = {p.index(a) < p.index(b)
                  for p in permutations(set((g,l,a,b))) if p.index(g) < p.index(l)}
    gold = "无法确定" if len(all_truths) == 2 else ("是" if True in all_truths else "否")
    expected = [a==g, b==l, a==l, b==g]
    text = "推导：事实"+g+l+"，问"+a+b+"，比"+"".join("是" if v else "否" for v in expected)+"；答案："+gold+"。"
    assert row["messages"][1] == {"role":"assistant", "content":text}
    assert row["answer"] == gold
    assert row["proof_components"] == {"fact":[g,l],"query":[a,b],"matches":expected}
    return (g,l), (a,b), tuple(expected)


class SizePairFields(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.out = Path(cls.temp.name)/"first"
        real_read = Path.read_bytes
        reads = []
        def guarded(path):
            if path.is_relative_to(ROOT) and path.name not in ("manifest.json", "persona.json", "train.direct.jsonl", "dev.direct.jsonl", "dev-shared.direct.jsonl"):
                raise AssertionError(f"unapproved base input {path}")
            reads.append(path)
            return real_read(path)
        with patch.object(Path,"read_bytes",guarded):
            cls.manifest = pair.prepare(cls.out)
        cls.reads = {p.relative_to(ROOT).as_posix() for p in reads if p.is_relative_to(ROOT)}

    def test_only_declared_inputs_and_full_views(self):
        allowed = {"manifest.json","persona.json",*(f"size/{v}.direct.jsonl" for v in ("train","dev","dev-shared"))}
        self.assertEqual(self.reads, allowed)
        self.assertEqual((self.out/"persona.json").read_bytes(), (ROOT/"persona.json").read_bytes())
        vocab = (self.out/"vocabulary.txt").read_text(encoding="utf-8")
        self.assertEqual(hashlib.sha256(vocab.encode()).hexdigest(),"8588536caeaae5260cab404d7afa1247d5ac08de01f908590646d767bb139e58")
        for view,n in (("train",1600),("dev",24),("dev-shared",192)):
            direct = f"size/{view}.direct.jsonl"
            proof = f"size/{view}.proof.jsonl"
            originals, derived = read_rows(ROOT/direct), read_rows(self.out/proof)
            self.assertEqual(len(derived),n)
            for before,after in zip(originals,derived,strict=True):
                self.assertEqual(after["messages"][0],before["messages"][0])
                self.assertEqual(after["answer_format"],"proof")
                self.assertNotEqual(after["source_version"], before["source_version"])
                lineage=after["derived_from"]
                self.assertEqual((lineage["id"],lineage["file"],lineage["source_version"]), (before["id"],direct,before["source_version"]))
                fixed={k:after[k] for k in before}
                for k in ("messages","answer_format","source_version"):
                    fixed[k]=before[k]
                self.assertEqual(fixed,before)
                check_render(after)
            self.assertEqual(self.manifest["files"][proof]["rows"], n)

    def test_exact_micro_sampling(self):
        micro=read_rows(self.out/"size/micro-train.proof.jsonl")
        full={r["id"]:r for r in read_rows(self.out/"size/train.proof.jsonl")}
        self.assertEqual(len(micro),96)
        self.assertEqual(len({r['id'] for r in micro}),96)
        self.assertEqual(Counter(r['answer'] for r in micro), {"是":32,"否":32,"无法确定":32})
        self.assertEqual(len({r['category'] for r in micro}),3)
        self.assertEqual({r['category'] for r in micro},{"size-label-"+v for v in ("是","否","无法确定")})
        worlds=defaultdict(list); unknown=Counter();slots=[set() for _ in range(4)]
        for r in micro:
            self.assertEqual({**r,'category':full[r['id']]['category']},full[r['id']])
            fact,query,bits=check_render(r)
            for slot,ch in zip(slots,fact+query):slot.add(ch)
            worlds[fact].append(r['answer'])
            if r['answer']=='无法确定': unknown[bits]+=1
        self.assertEqual(slots,[NAMES]*4)
        matches=bits_correct=0
        for r in micro:
            heuristic={"是":(1,1,0,0),"否":(0,0,1,1),"无法确定":(0,0,0,0)}[r['answer']]
            actual=check_render(r)[2]
            matches+=heuristic==actual
            bits_correct+=sum(x==y for x,y in zip(heuristic,actual))
        self.assertEqual((matches,bits_correct),(72,360))
        self.assertEqual(len(worlds),32)
        unordered={tuple(sorted(w)) for w in worlds}
        self.assertEqual(len(unordered),16)
        self.assertTrue(all(tuple(reversed(w)) in worlds for w in worlds))
        known=defaultdict(list)
        for row in micro:
            if row['answer']!='无法确定':
                fact,query,_=check_render(row)
                known[query].append((fact,row['answer']))
        self.assertEqual(len(known),32)
        for query,entries in known.items():
            self.assertEqual(set(entries),{(query,'是'),(query[::-1],'否')})
        self.assertTrue(all(g.count("是")==g.count("否")==g.count("无法确定")==1 for g in worlds.values()))
        self.assertEqual(unknown,{(False,False,False,False):8,
                                   **{tuple(i==j for i in range(4)):6 for j in range(4)}})
        self.assertEqual({r['id'] for r in pair.select_micro(list(reversed(list(full.values()))))},
                         {r['id'] for r in micro})

    def test_source_component_and_raw_fact_fold_isolation(self):
        owners={}
        for view in ("train","dev","dev-shared"):
            for r in read_rows(self.out/f"size/{view}.proof.jsonl"):
                fold = "train" if view=="train" else "dev"
                self.assertEqual(r['split'],fold)
                # A connected component links each identity below. Across-fold
                # connectivity necessarily contains an edge crossing the partition.
                for k in ("question","id","group","scene_group","source_story_group","parent_id","counterfactual_group","fact_scene","semantic_scene","root_source_world"):
                    self.assertEqual(owners.setdefault((k,r[k]),fold),fold)
                edge=check_render(r)[0]
                self.assertEqual(owners.setdefault(("unordered raw endpoints",tuple(sorted(edge))),fold),fold)

    def test_corrupt_sources_and_targets(self):
        original=read_rows(ROOT/"size/train.direct.jsonl")[0]
        for key,bad in (("answer","否"),("query_subject","甲球"),("facts",["己球比丁球大。"]),("question_negated",True)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                pair.derive({**original,key:bad}, "size/train.direct.jsonl", "hash")
        good=read_rows(self.out/"size/micro-train.proof.jsonl")[0]
        for change in ("bit","copy","gold","metadata"):
            row=deepcopy(good)
            if change=="metadata":
                row['proof_components']['matches'][0]=not row['proof_components']['matches'][0]
            else:
                text=row['messages'][1]['content']
                if change=="bit":
                    i=text.index("，比")+2
                elif change=="copy":
                    i=text.index("事实")+2
                else:
                    i=text.index("答案：")+3
                row['messages'][1]['content']=text[:i]+"错"+text[i+1:]
            with self.assertRaises(AssertionError):check_render(row)

    def test_reproducibility_hashes_oov_and_token_limits(self):
        second=Path(self.temp.name)/"second"
        pair.prepare(second)
        with self.assertRaises(FileExistsError):pair.prepare(self.out)
        self.assertEqual({p.relative_to(self.out) for p in self.out.rglob('*') if p.is_file()},
                         {p.relative_to(second) for p in second.rglob('*') if p.is_file()})
        vocab=set((self.out/"vocabulary.txt").read_text(encoding="utf-8"))
        self.assertEqual(len(vocab)+2,649)
        persona=json.loads((self.out/"persona.json").read_bytes())
        prefix="角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n".format(**persona)
        for path in [*self.manifest['files'],"manifest.json","README.md"]:
            raw=(self.out/path).read_bytes()
            self.assertEqual(raw,(second/path).read_bytes())
            if path in self.manifest['files']:
                self.assertEqual(hashlib.sha256(raw).hexdigest(),self.manifest['files'][path]['sha256'])
            if not path.endswith(".jsonl"):continue
            lens=[];gens=[]
            for row in map(json.loads,raw.splitlines()):
                u,a=(m['content'] for m in row['messages'])
                text=prefix+'问：'+u+'\n答：'+a+'\n'
                self.assertFalse(set(text)-vocab)
                lens.append(1+len(text));gens.append(len(a)+1)
            meta=self.manifest['files'][path]
            self.assertEqual((max(lens),max(gens)),(meta['max_training_input_tokens'],meta['max_gold_generation_tokens']))
            self.assertLessEqual(max(lens),4096);self.assertLessEqual(max(gens),64)


if __name__=="__main__":unittest.main()
