"""Prepare the information OR sampling experiment from its frozen parent package."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import tempfile

BASE = Path("data/reasoning-cohort-balance/v1")
BASE_HASH = "818ef15e862ed48244de338e48fca2beb64e203a963a2ae03df8cb5ae512c414"
TRAIN = "information/train.direct.jsonl"
CHOICES = re.compile(r"只能在([^或。]+)或([^或。]+)。")
SAMPLING = (
    "uniform category then uniform row; information eight categories each 1/8; "
    "or-inside and or-outside each 1/4, four non-OR kinds each 1/8; "
    "expected yes=5/16, no=5/16, unknown=3/8; size sampling inherited; "
    "category excluded from model input"
)
README = """# 信息判断训练采样：两候选成员关系

基础包为 `data/reasoning-cohort-balance/v1`，上游清单校验值记录在本包 manifest 中。原有 4,912 个问题沿用同样的消息、答案、顺序、事实世界和划分。只有信息训练文件中 768 行的 category 字段发生变化。该字段仅供训练采样器使用。

Go 采样器均匀选类别，再在该类别内均匀选行。两候选内按问题文本中的第一和第二候选各分 96 行，两候选外按肯定、否定问句各分 288 行。其余四类保留原分组。八组各占 1/8 采样概率，两候选内外各占 1/4；是、否、无法确定的期望比例分别为 31.25%、31.25%、37.5%。

开发集是已公开的有限内部诊断。旧 96 题和 48 题是其中已公开的回归子集，应单列成绩，不能重复计入独立样本数。模型对全球盲测或新环境的泛化仍待验证。内部留出文件按原字节传递，本阶段不对留出生成预测。采样方案不提供模型成绩。

复现时在项目根目录运行 `python -B scripts/prepare_information_or_focus.py --out <新目录>`。脚本校验上游清单和每个输入文件的 SHA256，并拒绝覆盖现有目录。
"""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def recategorize(data):
    lines = []
    counts = Counter()
    for line in data.splitlines(keepends=True):
        row = json.loads(line)
        category = row["category"]
        kind = row["contrast_kind"]
        if kind in ("or-inside", "or-outside"):
            original = category
            if original != "semantic-" + kind:
                raise ValueError("unexpected frozen source category")
            matches = CHOICES.findall(row["messages"][0]["content"])
            if len(matches) != 1:
                raise ValueError("expected one displayed pair of locations")
            first, second = matches[0]
            query = row["query_object"]
            if first == second or (query in (first, second)) != (kind == "or-inside"):
                raise ValueError("candidate membership inconsistent with source metadata")
            if kind == "or-inside":
                category += "-first" if query == first else "-second"
            else:
                if type(row["question_negated"]) is not bool:
                    raise ValueError("expected boolean question_negated")
                category += "-negative" if row["question_negated"] else "-positive"
            # Preserve every other byte, including exact message text and line endings.
            old_field = f'"category":"{original}"'.encode()
            if line.count(old_field) != 1:
                raise ValueError("expected one canonical top-level category field")
            line = line.replace(old_field, f'"category":"{category}"'.encode(), 1)
        counts[category] += 1
        lines.append(line)
    return b"".join(lines), dict(counts)


def prepare(out):
    if out.exists():
        raise FileExistsError(out)
    manifest_bytes = (BASE / "manifest.json").read_bytes()
    if sha256(manifest_bytes) != BASE_HASH:
        raise ValueError("frozen parent manifest mismatch")
    manifest = json.loads(manifest_bytes)
    manifest.update(kind="metadata-only information OR sampling", base_manifest_sha256=BASE_HASH,
                    generator_sha256=sha256(Path(__file__).read_bytes()), sampling=SAMPLING)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        staging = Path(temp) / "package"
        for name, entry in manifest["files"].items():
            data = (BASE / name).read_bytes()
            if sha256(data) != entry["sha256"]:
                raise ValueError(f"frozen input digest mismatch: {name}")
            if name == TRAIN:
                data, entry["category_counts"] = recategorize(data)
                entry["sha256"] = sha256(data)
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (staging / "manifest.json").write_bytes(
            (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
        )
        (staging / "README.md").write_bytes(README.encode())
        staging.rename(out)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    manifest = prepare(parser.parse_args().out)
    print(json.dumps(manifest["files"][TRAIN]["category_counts"], sort_keys=True))
