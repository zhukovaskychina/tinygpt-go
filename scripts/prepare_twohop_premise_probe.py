"""Form strictly paired premise and conclusion questions from the same printed two-hop evidence."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from audit_small_query_triad import parse
from eval_binding_multihop import sha


def read(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def questions(rows, panel, train_prompts):
    pairs = defaultdict(dict)
    for row in rows:
        if row["hops"] == 2 and row["world"] in ("positive", "negative") and row["representation"] in ("base", "augmented"):
            key = row["scene"], row["representation"], row["world"]
            if row["cell"] in pairs[key]:
                raise ValueError("duplicate direction")
            pairs[key][row["cell"]] = row
    for (scene, rep, world), cases in pairs.items():
        fwd, rev = cases["forward"], cases["reverse"]
        prefix, _ = fwd["question"].rsplit("。", 1)
        if prefix != rev["question"].rsplit("。", 1)[0]:
            raise ValueError("different evidence in paired conclusions")
        _, (left, right, sign), edges, names, gold, hops = parse(fwd["question"])
        if hops != 2 or gold != fwd["answer"] or parse(rev["question"])[1] != (right, left, sign):
            raise ValueError("wrong source conclusion")
        a, b = (left, right) if (gold == "是") == (sign == "大") else (right, left)
        mids = [m for m in names if (a, m) in edges and (m, b) in edges]
        if len(mids) != 1:
            raise ValueError("witness is not unique")
        mid = mids[0]
        group = "/".join((panel, scene, rep, world))
        items = [("conclusion-forward", left, right, hops), ("conclusion-reverse", right, left, hops)]
        for leg, u, v in (("first", a, mid), ("second", mid, b)):
            items.extend([(leg + "-descending", u, v, 1), (leg + "-ascending", v, u, 1)])
        for role, u, v, length in items:
            text = f"{prefix}。{u}比{v}{sign}吗？"
            _, _, actual_edges, _, answer, distance = parse(text)
            if actual_edges != edges or distance != length or answer not in ("是", "否"):
                raise ValueError("printed question lacks the expected proof")
            if role.startswith("conclusion"):
                original = cases[role.split("-")[1]]
                if original["question"] != text or original["answer"] != answer:
                    raise ValueError("conclusion changed in rendering")
            yield dict(id=group + "/" + role, group=group, view=rep, slot="label", style=fwd["style"],
                       hops=length, question=text, answer=answer, role=role, panel=panel, scene=scene, world=world,
                       layout=fwd.get("layout", fwd["stage"]), cohort=fwd["cohort"], midpoint=mid,
                       original_id=fwd["id"] if role != "conclusion-reverse" else rev["id"],
                       compact_training_prompt=text in train_prompts,
                       messages=[{"role": "user", "content": text}, {"role": "assistant", "content": "答案：" + answer + "。"}])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("course", "interventions", "equal-degree", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    sources = {"fit": args.course / "fit.jsonl", "fit-other-names": args.interventions / "others/fit.jsonl",
               "course-open": args.course / "open.jsonl", "new-structure": args.equal_degree / "open.jsonl"}
    hashes = {"fit": "1a8783a55006f9b47747b21306113ba949e7fe0a029050181c4857655e25da08",
              "fit-other-names": "cd739f1730d721fca4316eff4645fa758e19d1dbc4d89d73f3339359c0091b6b",
              "course-open": "8a5ca93a9139bbfe4061566d341c593a0e042a37c28e5ec0da7b3badb405fac3",
              "new-structure": "1fd27b7df9c45dd3197750a1e9740d4c1e7b1cdd62b22268cafe9eb18bf32430"}
    train = args.course / "train.jsonl"
    if sha(train) != "74cd7d59f4463eed8e10bef8e3d41c0296b45dfe4a6c7ffb9052234b5ca3573f":
        raise ValueError("training reference changed")
    train_prompts = {x["question"] for x in read(train)}
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = {"generation": sha(__file__), "train_sha256": sha(train), "sources": hashes, "panels": {}}
    for panel, path in sources.items():
        if sha(path) != hashes[panel]:
            raise ValueError("frozen input changed: " + panel)
        rows = list(questions(read(path), panel, train_prompts))
        count = 960 if panel == "new-structure" else 1920
        if len(rows) != count or len({x["id"] for x in rows}) != count or sum(x["answer"] == "是" for x in rows) != count // 2:
            raise ValueError("incomplete or unbalanced premise panel")
        output = args.out / (panel + ".jsonl")
        with output.open("x", encoding="utf8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
        manifest["panels"][panel] = {"rows": count, "sha256": sha(output),
            "literal_premise_rows_in_compact_train": sum(x["compact_training_prompt"] for x in rows if x["hops"] == 1),
            "literal_conclusion_rows_in_compact_train": sum(x["compact_training_prompt"] for x in rows if x["hops"] == 2)}
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    print(json.dumps(manifest["panels"]))


if __name__ == "__main__":
    main()
