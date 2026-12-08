"""Stratify frozen single-fact role predictions by the actual lengths of both entities."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def rows(path):
    with path.open("rb") as source:
        yield from map(json.loads, source)


def summarize(pack, results):
    inputs = json.loads((results / "inputs.json").read_bytes())
    output = {"model_sha256": inputs["model_sha256"], "splits": {}}
    for split in ("train", "dev-known", "dev-novel"):
        data = pack / f"{split}.jsonl"
        raw = results / f"{split}.raw.jsonl"
        summary = json.loads((results / f"{split}.summary.json").read_bytes())
        if sha(data) != inputs["source_files"][split] or sha(raw) != summary["raw_sha256"]:
            raise ValueError("input identity changed")
        gold = {r["id"]: r for r in rows(data)}
        seen = set()
        groups = defaultdict(list)
        for r in rows(raw):
            ref = gold[r["id"]]
            if (r["id"] in seen or r["answer"] != ref["answer"] or r["question"] != ref["question"]
                    or r["group"] != ref["group"] or r["slot"] != ref["slot"] or r["style"] != ref["profile"]):
                raise ValueError("prediction and frozen item disagree")
            seen.add(r["id"])
            if r["slot"] not in ("larger", "smaller"):
                continue
            strict = r["raw"] == f"答案：{r['answer']}。" and r["finish_reason"] in ("newline", "eos")
            if strict != r["correct"]:
                raise ValueError("strict raw-text and stop scores disagree")
            groups[r["group"]].append((r, ref))
        if seen != gold.keys():
            raise ValueError("incomplete frozen panel")
        pair_counts = defaultdict(Counter)
        name_counts = defaultdict(Counter)
        for predictions in groups.values():
            first = predictions[0][1]
            lengths = sorted(map(len, first["pair"]))
            signature = "+".join(map(str, lengths))
            profile = first["profile"]
            if len(predictions) != 8:
                raise ValueError("incomplete role group")
            tally = pair_counts[profile, signature]
            tally["pairs"] += 1
            tally["all8"] += all(r["correct"] for r, _ in predictions)
            for name in first["pair"]:
                values = [r["correct"] for r, _ in predictions if r["answer"] == name]
                if len(values) != 4:
                    raise ValueError("unbalanced gold role name")
                tally = name_counts[profile, len(name)]
                tally["names"] += 1
                tally["all4"] += all(values)
        result = {"raw_sha256": sha(raw), "source_sha256": sha(data), "both_name_lengths": {},
                  "gold_name_length_four_role_queries": {}}
        for (profile, signature), value in sorted(pair_counts.items()):
            result["both_name_lengths"].setdefault(profile, {})[signature] = dict(value)
        for (profile, length), value in sorted(name_counts.items()):
            result["gold_name_length_four_role_queries"].setdefault(profile, {})[str(length)] = dict(value)
        output["splits"][split] = result
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-pack", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = summarize(args.original_pack, args.results)
    with args.out.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(result, out, indent=2)
        out.write("\n")
