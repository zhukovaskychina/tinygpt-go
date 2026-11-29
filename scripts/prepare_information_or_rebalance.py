"""Build a deterministic sampler view balancing OR-inside and OR-outside."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-information-or-focus/v1/information"
SOURCE_MANIFEST = ROOT / "data/reasoning-information-or-focus/v1/manifest.json"
TARGET_COPIES = {
    "semantic-or-outside-positive": 3,
    "semantic-or-outside-negative": 3,
    "semantic-or-inside-first": 2,
    "semantic-or-inside-second": 2,
}
COPY_FIELDS = {"id", "category", "sampling_copy", "sampling_source_id"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path) -> list[dict]:
    return [json.loads(s) for s in path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]


def write_rows(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for r in rows), encoding="utf-8")


def build(out: Path) -> dict:
    if out.exists():
        raise FileExistsError(f"Preserve existing output directory: {out}")
    train = SOURCE / "train.direct.jsonl"
    dev = SOURCE / "dev.direct.jsonl"
    rows, dev_rows = read_rows(train), read_rows(dev)
    expected = Counter({"semantic-in-outside":448,"semantic-in-inside":64,"semantic-or-outside-positive":288,"semantic-or-outside-negative":288,"semantic-or-inside-first":96,"semantic-or-inside-second":96,"semantic-not-outside":448,"semantic-not-inside":64})
    if Counter(r["category"] for r in rows) != expected or len({r["id"] for r in rows}) != 1792:
        raise ValueError("Source split changed")
    weighted = []
    for row in rows:
        n = TARGET_COPIES.get(row["category"], 1)
        if n > 1 and row["answer"] not in {"是", "否", "无法确定"}:
            raise ValueError("Target category label changed")
        for i in range(n):
            clone = dict(row)
            if n > 1:
                clone.update(sampling_source_id=row["id"], sampling_copy=i,
                             id=f"{row['id']}-rebalance-{i}", category=f"{row['category']}-sampler-copy-{i}")
            weighted.append(clone)
    counts = Counter(r["category"] for r in weighted)
    if len(weighted) != 3136 or len(counts) != 14:
        raise ValueError(f"Unexpected sampler layout: {len(weighted)} rows / {len(counts)} categories")
    out.mkdir(parents=True)
    train_out, dev_out = out / "train.direct.jsonl", out / "dev.direct.jsonl"
    write_rows(train_out, weighted)
    dev_out.write_bytes(dev.read_bytes())
    source_by_id = {r["id"]: r for r in rows}
    lineage: dict[str, list[dict]] = {}
    for r in read_rows(train_out):
        lineage.setdefault(r.get("sampling_source_id", r["id"]), []).append(r)
    for ident, source in source_by_id.items():
        copies = lineage.get(ident, [])
        expected_copies = TARGET_COPIES.get(source["category"], 1)
        if len(copies) != expected_copies:
            raise ValueError(f"Incorrect lineage for {ident}")
        normalized = {k:v for k,v in source.items() if k not in COPY_FIELDS}
        if any({k:v for k,v in c.items() if k not in COPY_FIELDS} != normalized for c in copies):
            raise ValueError(f"Clone changed semantic content: {ident}")
    if dev_out.read_bytes() != dev.read_bytes():
        raise ValueError("Dev must remain byte-identical")
    manifest = {
      "schema":"information-or-inside-outside-rebalance-v1",
      "source_manifest_sha256":digest(SOURCE_MANIFEST),"source_train_sha256":digest(train),"source_dev_sha256":digest(dev),
      "generator_sha256":digest(Path(__file__)),
      "policy":{"purpose":"sampler reallocation diagnostic; no new questions or labels","sampler":"C7 uniformly samples category then row","unique_source_rows":1792,"sampler_view_rows":3136,"category_count":14,"or_outside_expected_draw_share":"6/14=42.86% (base 2/8=25%)","or_inside_expected_draw_share":"4/14=28.57% (base 2/8=25%)","other_categories_expected_draw_share":"4/14=28.57%","dev_byte_identical":True,"holdout_read":False},
      "files":{"train.direct.jsonl":{"sha256":digest(train_out),"rows":len(weighted),"category_counts":dict(sorted(counts.items()))},"dev.direct.jsonl":{"sha256":digest(dev_out),"rows":len(dev_rows)}},
      "copy_multiplicity":TARGET_COPIES}
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (out/"README.md").write_text("# 信息判断采样再平衡\n\n本视图不增加问答，只按C7均匀类别采样提高OR-inside与OR-outside权重。唯一来源仍1792题；训练视图3136行，开发集与源文件字节相同。类别总数14：OR-outside 6/14、OR-inside 4/14、其余4/14。训练和评测时规则求解器不参与模型回答。详见manifest.json。\n",encoding="utf-8")
    return manifest


def main() -> None:
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=ROOT/"data/reasoning-information-or-rebalance/v1")
    args=parser.parse_args()
    print(json.dumps(build(args.out),ensure_ascii=False,indent=2))

if __name__=="__main__": main()
