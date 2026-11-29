"""Split the shared-endpoint unknown sampler category into two equal buckets."""
import argparse
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-size-pair-fields/v1"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(out: Path) -> dict:
    if out.exists():
        raise FileExistsError(f"Preserve existing output directory: {out}")
    shutil.copytree(SOURCE, out)
    train_path = out / "size/train.proof.jsonl"
    rows = [json.loads(s) for s in train_path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
    counts = Counter(r["category"] for r in rows)
    if len(rows) != 1600 or counts != Counter({
        "size-unknown-disjoint": 880,
        "size-unknown-shared-endpoint": 640,
        "size-label-是": 40,
        "size-label-否": 40,
    }):
        raise ValueError(f"Unexpected frozen training categories: {counts}")
    targets = [r for r in rows if r["category"] == "size-unknown-shared-endpoint"]
    if len(targets) != 640 or len({r["id"] for r in targets}) != 640:
        raise ValueError("Shared-endpoint unknown category changed")
    # Stable SHA ranking yields two non-overlapping, exactly equal sampler buckets.
    ordered = sorted(targets, key=lambda row: hashlib.sha256(row["id"].encode("utf-8")).hexdigest())
    bucket_for_id = {row["id"]: int(index >= 320) for index, row in enumerate(ordered)}
    for row in targets:
        bucket = bucket_for_id[row["id"]]
        row["category"] = f"size-unknown-shared-endpoint-bucket-{bucket}"
    bucket_counts = Counter(r["category"] for r in rows)
    if bucket_counts != Counter({
        "size-unknown-disjoint": 880,
        "size-unknown-shared-endpoint-bucket-0": 320,
        "size-unknown-shared-endpoint-bucket-1": 320,
        "size-label-是": 40,
        "size-label-否": 40,
    }):
        raise ValueError(f"Expected five balanced sampler buckets, got {bucket_counts}")
    train_path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for r in rows), encoding="utf-8")
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    entry = manifest["files"]["size/train.proof.jsonl"]
    entry["sha256"] = sha(train_path)
    entry["category_counts"] = dict(sorted(bucket_counts.items()))
    manifest["sampler_rebalance"] = {
        "source_manifest_sha256": sha(SOURCE / "manifest.json"),
        "changed_only": "sampler category metadata; all messages, labels, IDs, facts and folds unchanged",
        "shared_endpoint_unknown_buckets": dict(sorted((k, v) for k, v in bucket_counts.items() if "shared-endpoint" in k)),
        "expected_draw_share": {
            "shared_endpoint_unknown": "2/5=40% (base 1/4=25%)",
            "disjoint_unknown": "1/5=20%",
            "yes": "1/5=20%",
            "no": "1/5=20%",
        },
        "dev_and_aux_byte_identical": True,
        "heldout_read": False,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "README-rebalance.md").write_text(
        "# 共享端点未知类采样再平衡\n\n"
        "相对原size-pair-fields/v1只更改1600条训练视图中640条共享端点未知题的采样category元数据。"
        "按题ID SHA256奇偶稳定划分为两个不重叠320题类别。C7均匀抽类别时，该关系组总曝光从25%升至40%；"
        "不增加样本、不改变messages/标签/ID/事实/划分。开发24题、共享未知辅助192题及所有其它材料逐字节保留。"
        "该实验只检验采样权重的影响，不代表已经得到大小比较能力。\n", encoding="utf-8")
    return {
        "train_sha256": sha(train_path), "manifest_sha256": sha(manifest_path),
        "train_rows": len(rows), "category_counts": dict(sorted(bucket_counts.items())),
        "dev_unchanged": sha(out / "size/dev.proof.jsonl") == sha(SOURCE / "size/dev.proof.jsonl"),
        "aux_unchanged": sha(out / "size/dev-shared.proof.jsonl") == sha(SOURCE / "size/dev-shared.proof.jsonl"),
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=ROOT / "data/reasoning-size-pair-rebalance/v1")
    args = p.parse_args()
    print(json.dumps(build(args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
