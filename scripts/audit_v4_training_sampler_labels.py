"""Audit the effective class distribution of TinyGPT's category sampler."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "original_33_replay": ROOT / "data/reasoning-expansion/original-33-replay-v1/train.proof.jsonl",
    "v4_all_kinds": ROOT / "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl",
}
OUTPUT = ROOT / "out/reasoning-expansion/v4-answer-sampler-audit-v1.json"
LABELS = ("是", "否", "无法确定")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def audit_dataset(data: Path) -> dict:
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    difficulty_counts: dict[str, Counter[str]] = defaultdict(Counter)
    total: Counter[str] = Counter()
    with data.open("r", encoding="utf-8-sig") as source:
        for line_no, line in enumerate(source, 1):
            row = json.loads(line)
            category = row.get("category", "")
            label = row.get("answer", "")
            difficulty = row.get("difficulty", "")
            if label not in LABELS or not category or not difficulty:
                raise ValueError(f"invalid task/category/answer fields at line {line_no}")
            counts[category][label] += 1
            difficulty_counts[f"{category}/{difficulty}"][label] += 1
            total[label] += 1
    categories = sorted(counts)
    if not categories:
        raise ValueError("empty training set")
    # chat_cli.go samples a category uniformly, then a row uniformly inside it.
    sampled_probabilities = {
        label: sum(counts[c][label] / sum(counts[c].values()) for c in categories) / len(categories)
        for label in LABELS
    }
    return {
        "training_file": str(data.relative_to(ROOT)).replace("\\", "/"),
        "training_sha256": sha256(data),
        "row_count": sum(total.values()),
        "row_counts_by_category_and_label": {
            category: {label: counts[category][label] for label in LABELS}
            for category in categories
        },
        "row_counts_by_task_difficulty_and_label": {
            key: {label: difficulty_counts[key][label] for label in LABELS}
            for key in sorted(difficulty_counts)
        },
        "total_row_counts_by_label": {label: total[label] for label in LABELS},
        "effective_sampler_probability_by_label": sampled_probabilities,
        "effective_sampler_expected_counts_per_10000_draws": {
            label: 10000 * probability for label, probability in sampled_probabilities.items()
        },
    }


def main() -> None:
    datasets = {name: audit_dataset(path) for name, path in FILES.items()}
    result = {
        "schema": "reasoning-training-sampler-label-audit-v2",
        "sampler_source": "chat_cli.go: category chosen uniformly, then row chosen uniformly within that category",
        "datasets": datasets,
        "caveats": [
            "Expected sampling frequencies are exact probabilities under the implemented category-first sampler; a finite seeded run can deviate by chance.",
            "This audits label frequency only; it does not prove that relation cues are learnable or used.",
        ],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUTPUT)


if __name__ == "__main__":
    main()
