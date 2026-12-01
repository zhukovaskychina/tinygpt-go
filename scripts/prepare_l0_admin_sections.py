"""Render the frozen v2 administrative tasks as source and instruction fields."""
import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sections(row):
    question = row["question"]
    # v2 support for closed-book and comparison rows includes the answer.
    # These two tasks have no separate fact visible in the original prompt.
    if row["task"] in {"l0-t14", "l0-t15"}:
        return "", question
    fact, = row["support"]
    if question.count(fact) != 1:
        raise ValueError(f"Expected one fact in {row['id']}")
    if question.startswith(fact):
        instruction = question[len(fact):]
    elif question.endswith(fact):
        instruction = question[:-len(fact)]
        if instruction.endswith("："):
            instruction = instruction[:-1] + "。"
    else:
        raise ValueError(f"Unexpected fact position in {row['id']}")
    return fact, instruction


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/l0-admin-entities/v2-paraphrase"))
    parser.add_argument("--out", type=Path, default=Path("data/l0-admin-entities/v3-sections"))
    args = parser.parse_args()
    parent = args.source / "manifest.json"
    if sha(parent) != "0dfd58b2f312a1157548259e0304a649909f7ea0cebf2c5eec1d55f634269d1e":
        raise ValueError("Unexpected v2 manifest")
    manifest = json.loads(parent.read_text(encoding="utf-8"))
    manifest["source_manifest_sha256"] = sha(parent)
    manifest["layout"] = "原文：{fact}\n问题：{instruction}"
    manifest["empty_source_tasks"] = ["l0-t14", "l0-t15"]
    args.out.mkdir(parents=True, exist_ok=False)
    for name, meta in manifest["files"].items():
        source = args.source / name
        if sha(source) != meta["sha256"]:
            raise ValueError(f"v2 hash mismatch for {name}")
        rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]
        destination = args.out / name
        destination.parent.mkdir(exist_ok=True)
        with destination.open("x", encoding="utf-8", newline="\n") as output:
            for row in rows:
                fact, instruction = sections(row)
                question = manifest["layout"].format(fact=fact, instruction=instruction)
                row["question"] = question
                row["messages"][0]["content"] = question
                row["source_version"] = "l0-admin-entities-v3-sections"
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
        meta["sha256"] = sha(destination)
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
