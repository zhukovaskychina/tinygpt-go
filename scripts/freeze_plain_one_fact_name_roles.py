"""Freeze the single-fact pairs with ordinary untagged questions and audit the final training text."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from audit_held_name_exposure import NameMatcher
from eval_one_fact_name_roles import audit_pair


ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "data/reasoning-diagnostics/matched-binding-names-open-v1/mappings.jsonl"
PANEL_SHA = "2d272b5430b3a48b7dbdbeedd9d348eea94dbbe6554c414e1e1f9bfcdaf4daaa"
TAG = "【抽取】"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


def build(source, destination):
    if destination.exists():
        raise FileExistsError(destination)
    source_manifest = source / "manifest.json"
    manifest = json.loads(source_manifest.read_bytes())
    if manifest["schema"] != "one-fact-name-roles-v1" or sha(PANEL) != PANEL_SHA:
        raise ValueError("unexpected source or changed public control panel")
    names = [name for line in PANEL.read_bytes().splitlines()
             for name in json.loads(line)["names_in_role_order"]["public_novel"]]
    if len(names) != 400 or len(set(names)) != 400:
        raise ValueError("expected 400 distinct public control names")
    matcher = NameMatcher(names)
    files = {}
    role_counts = Counter()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as work:
        stage = Path(work) / "data"
        stage.mkdir()
        for split in ("train", "dev-known", "dev-novel"):
            name = split + ".jsonl"
            old = source / name
            locked = manifest["files"][name]
            if sha(old) != locked["sha256"]:
                raise ValueError(f"{name} changed since source-name exposure audit")
            total = 0
            group = []
            with old.open("rb") as inputs, (stage/name).open("xb") as out:
                for row in map(json.loads, inputs):
                    q = row["question"]
                    if not q.startswith(TAG) or row["messages"][0] != {"role": "user", "content": q}:
                        raise ValueError("source has no ordinary, single removable task tag")
                    plain = q[len(TAG):]
                    if "【" in plain or "】" in plain:
                        raise ValueError("additional task tag")
                    row["question"] = plain
                    row["messages"][0]["content"] = plain
                    if split == "train":
                        for msg in row["messages"]:
                            role_counts[msg["role"]] += 1
                            if any(matcher.hits(msg["content"])):
                                raise ValueError("public control name in a visible training message")
                    group.append(row)
                    if len(group) == 24:
                        audit_pair(group, user_prompt_tag="")
                        group = []
                    total += 1
                    out.write((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
            if group or total != locked["rows"]:
                raise ValueError("source groups incomplete")
            files[name] = {**locked, "sha256": sha(stage/name)}
        panel = {"source_sha256": sha(PANEL), "public_names": len(names), "messages_by_role": dict(role_counts),
                 "matching_messages": 0, "training_sha256": files["train.jsonl"]["sha256"]}
        save(stage/"public-panel-exclusion.json", panel)
        seal_tool = ROOT/"scripts/seal_name_corpus.py"
        proc = subprocess.run([sys.executable, str(seal_tool), "--recheck", "train.jsonl"],
                              cwd=stage, capture_output=True, check=True, encoding="utf-8")
        seal = json.loads(proc.stdout)
        if seal["matched_reserved_names"] or list(seal["sources"].values()) != [files["train.jsonl"]["sha256"]]:
            raise ValueError("anonymous reservation recheck failed")
        save(stage/"reservation-recheck.json", seal)
        manifest.update(schema="one-fact-name-roles-v2-plain", user_prompt_tag="", files=files,
                        source_manifest_sha256=sha(source_manifest), plain_converter_sha256=sha(Path(__file__)),
                        public_panel_exclusion_sha256=sha(stage/"public-panel-exclusion.json"),
                        reservation_aggregate_sha256=sha(stage/"reservation-recheck.json"))
        save(stage/"manifest.json", manifest)
        stage.rename(destination)
    print(json.dumps(files))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.source, args.out)
