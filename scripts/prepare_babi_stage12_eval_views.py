"""Create exact concatenated stage-1/2 dev and package-holdout views for scoring."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/babi-zh-stage12/v1"
CURR = DATA / "curriculum"
OUT = ROOT / "out/reasoning-expansion/babi-zh-stage12-v1/eval-data"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def encode(rows: list[dict]) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for r in rows).encode("utf-8")


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"Preserve existing evaluation views: {OUT}")
    train = read(CURR / "stage2-with-stage1-replay.train.proof.jsonl")
    vocab = set((DATA / "vocabulary.txt").read_text(encoding="utf-8-sig"))
    inputs = {}
    result = {}
    OUT.mkdir(parents=True)
    for split, total in (("dev", 906), ("holdout", 902)):
        sources = [CURR / f"stage1.{split}.proof.jsonl", CURR / f"stage2.{split}.proof.jsonl"]
        rows = [r for path in sources for r in read(path)]
        if len(rows) != total or len({r["id"] for r in rows}) != total:
            raise ValueError(f"unexpected {split} row count or duplicate IDs")
        if {r.get("scene_group", r["group"]) for r in rows} & {r.get("scene_group", r["group"]) for r in train}:
            raise ValueError(f"{split} groups overlap training mix")
        for row in rows:
            if set(row["question"] + row["messages"][1]["content"]) - vocab:
                raise ValueError(f"OOV character in {row['id']}")
        target = OUT / f"stage1-and-stage2.{split}.proof.jsonl"
        payload = encode(rows)
        target.write_bytes(payload)
        result[split] = {"path": str(target.relative_to(ROOT)).replace("\\", "/"), "rows": len(rows), "sha256": hashlib.sha256(payload).hexdigest()}
        inputs[split] = [{"path": str(p.relative_to(ROOT)).replace("\\", "/"), "sha256": digest(p)} for p in sources]
    manifest = {
        "schema": "babi-stage12-evaluation-view-v1",
        "inputs": inputs,
        "outputs": result,
        "training_mix_sha256": digest(CURR / "stage2-with-stage1-replay.train.proof.jsonl"),
        "source_manifest_sha256": digest(DATA / "manifest.json"),
        "independent_samples_added": 0,
        "policy": "exact concatenation of existing source dev/holdout rows; no regeneration, selection, or model inference",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
