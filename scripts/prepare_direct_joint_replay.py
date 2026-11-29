#!/usr/bin/env python3
"""Create an answer-only view of the frozen comparison/info/numeric replay data.

This is an offline target-format transform: it copies each original user prompt,
preserves all row metadata, and derives the assistant text only from the audited
`answer` field. It does not solve questions or run during inference.
"""
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "babi-zh-stage12" / "v1" / "joint-numeric-v1"
OUT = DATA / "direct-answer-v2"
VOCAB = ROOT / "data" / "babi-zh-stage12" / "v1" / "vocabulary.txt"
SPLITS = {"train": DATA / "train.jsonl", "dev": DATA / "combined-dev.jsonl"}
ALLOWED = {"是", "否", "无法确定"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_rows(path: Path):
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{line_no}: {e}") from e


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=False)
    vocab = set(VOCAB.read_text(encoding="utf-8").strip("\r\n"))
    manifest = {
        "version": "direct-answer-v2",
        "source_train": str(SPLITS["train"].relative_to(ROOT)),
        "source_dev": str(SPLITS["dev"].relative_to(ROOT)),
        "source_sha256": {name: sha256(path) for name, path in SPLITS.items()},
        "vocabulary": str(VOCAB.relative_to(ROOT)),
        "vocabulary_sha256": sha256(VOCAB),
        "target_rule": "preserve user; assistant becomes 答案：{row.answer}。; metadata unchanged",
        "runtime_solver": False,
        "splits": {},
    }
    for name, source in SPLITS.items():
        target = OUT / f"{name}.jsonl"
        count = 0
        oov = {}
        labels = {label: 0 for label in sorted(ALLOWED)}
        with target.open("w", encoding="utf-8", newline="\n") as out:
            for row in read_rows(source):
                answer = row.get("answer")
                if answer not in ALLOWED:
                    raise ValueError(f"{row.get('id')}: invalid answer {answer!r}")
                messages = row.get("messages")
                if not isinstance(messages, list) or len(messages) != 2 or messages[0].get("role") != "user":
                    raise ValueError(f"{row.get('id')}: unexpected source message shape")
                row["messages"] = [messages[0], {"role": "assistant", "content": f"答案：{answer}。"}]
                text = row["messages"][0]["content"] + row["messages"][1]["content"]
                for ch in text:
                    if ch not in vocab:
                        oov[ch] = oov.get(ch, 0) + 1
                labels[answer] += 1
                out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                count += 1
        if oov:
            raise ValueError(f"{name}: target vocabulary has OOV characters: {oov}")
        manifest["splits"][name] = {
            "rows": count,
            "sha256": sha256(target),
            "answer_counts": labels,
            "oov_codepoints": 0,
        }
    manifest_path = OUT / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
