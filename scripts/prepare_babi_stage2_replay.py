"""Build a reproducible bAbI stage-2 train view with equal stage-1 replay."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/babi-zh-stage12/v1"
CURRICULUM = DATA / "curriculum"
OUT = CURRICULUM / "stage2-with-stage1-replay.train.proof.jsonl"
MANIFEST = CURRICULUM / "stage2-with-stage1-replay.manifest.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def encode(rows: list[dict]) -> bytes:
    return "".join(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for row in rows).encode("utf-8")


def main() -> None:
    if OUT.exists() or MANIFEST.exists():
        raise FileExistsError("Refusing to overwrite stage-2 replay artifacts")
    paths = {
        "stage1": CURRICULUM / "stage1.train.proof.jsonl",
        "stage2": CURRICULUM / "stage2.train.proof.jsonl",
        "stage1_dev": CURRICULUM / "stage1.dev.proof.jsonl",
        "stage2_dev": CURRICULUM / "stage2.dev.proof.jsonl",
        "stage1_holdout": CURRICULUM / "stage1.holdout.proof.jsonl",
        "stage2_holdout": CURRICULUM / "stage2.holdout.proof.jsonl",
        "vocab": DATA / "vocabulary.txt",
        "source_manifest": DATA / "manifest.json",
    }
    source_manifest = json.loads(paths["source_manifest"].read_text(encoding="utf-8-sig"))
    for key, path in paths.items():
        if key == "source_manifest":
            continue
        manifest_name = str(path.relative_to(DATA)).replace("\\", "/")
        expected = source_manifest.get("files", {}).get(manifest_name)
        if not expected or expected.get("sha256") != digest(path) or expected.get("bytes") != path.stat().st_size:
            raise ValueError(f"source manifest mismatch: {manifest_name}")
    stage1, stage2 = read(paths["stage1"]), read(paths["stage2"])
    dev = read(paths["stage1_dev"]) + read(paths["stage2_dev"])
    holdout = read(paths["stage1_holdout"]) + read(paths["stage2_holdout"])
    vocab = set(paths["vocab"].read_text(encoding="utf-8-sig"))
    if len(stage1) != 1280 or len(stage2) != 1280 or len(dev) != 906 or len(holdout) != 902:
        raise ValueError(f"unexpected row counts: stage1={len(stage1)}, stage2={len(stage2)}, dev={len(dev)}, holdout={len(holdout)}")
    seen = set()
    for label, rows in (("stage1", stage1), ("stage2", stage2), ("dev", dev), ("holdout", holdout)):
        ids = set()
        for row in rows:
            if row.get("task") not in {"size", "information"} or row.get("answer_format") != "proof":
                raise ValueError(f"unexpected task/protocol in {label}")
            if row["id"] in ids:
                raise ValueError(f"duplicate ID inside {label}: {row['id']}")
            ids.add(row["id"])
            assistant = row["messages"][1]["content"]
            if not assistant.startswith("推导：") or "；答案：" not in assistant or not row.get("support"):
                raise ValueError(f"missing grounded support target: {row['id']}")
            if any(set(message["content"]) - vocab for message in row["messages"]):
                raise ValueError(f"out-of-vocabulary text: {row['id']}")
            if row["id"] in seen and label in {"stage1", "stage2"}:
                raise ValueError(f"duplicate training ID: {row['id']}")
            if label in {"stage1", "stage2"}:
                seen.add(row["id"])
    if {r["group"] for r in stage1 + stage2} & {r["group"] for r in dev}:
        raise ValueError("training and development groups overlap")
    if {r["group"] for r in stage1 + stage2} & {r["group"] for r in holdout}:
        raise ValueError("training and package holdout groups overlap")
    rows = stage1 + stage2  # Equal-sized folds yield 50% step-1 replay without duplicated rows.
    payload = encode(rows)
    OUT.write_bytes(payload)
    file_records = {}
    for name, path in paths.items():
        file_records[name] = {"path": str(path.relative_to(ROOT)).replace("\\", "/"), "sha256": digest(path)}
    result = {
        "schema": "babi-stage2-with-stage1-replay-v1",
        "source_manifest_sha256": digest(paths["source_manifest"]),
        "input_files": file_records,
        "output": {"path": str(OUT.relative_to(ROOT)).replace("\\", "/"), "sha256": hashlib.sha256(payload).hexdigest(), "rows": len(rows)},
        "training_mix": {"stage1_replay_rows": len(stage1), "stage2_rows": len(stage2), "stage1_replay_fraction": 0.5},
        "dev_rows_not_in_training": len(dev),
        "holdout_rows_not_in_training": len(holdout),
        "selected_tasks": ["size", "information"],
        "excluded_tasks": ["position"],
        "answer_protocol": "grounded proof with source support facts, then final answer",
        "max_context": 4096,
        "runtime_solver": False,
    }
    MANIFEST.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
