"""Replace generic reasoning targets with verifiable offline-derived evidence text."""
from __future__ import annotations

import collections
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NUMERIC = ROOT / "data/numeric-size-joint/v4/train.jsonl"
BABI_JOINT = ROOT / "data/babi-zh-stage12/v1/joint-numeric-v1/train.jsonl"
OUT = ROOT / "data/babi-zh-stage12/v1/grounded-joint-v2"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows), encoding="utf-8")


def answer_text(row: dict, rationale: str) -> str:
    return f"推导：{rationale}；答案：{row['answer']}。"


def statements(question: str) -> list[str]:
    return [part.strip() for part in re.split(r"[。！？?]", question) if part.strip()]


REL_PATTERNS = (
    re.compile(r"^(.+?)比(.+?)大$"),
    re.compile(r"^(.+?)大于(.+?)$"),
)
QUERY_PATTERNS = (
    re.compile(r"^(.+?)比(.+?)大吗$"),
    re.compile(r"^(.+?)大于(.+?)吗$"),
)


def relation_pair(statement: str, patterns: tuple[re.Pattern[str], ...]) -> tuple[str, str] | None:
    for pattern in patterns:
        match = pattern.fullmatch(statement.strip())
        if match:
            left = re.split(r"[：:,，]", match.group(1))[-1].strip()
            right = re.split(r"[：:,，]", match.group(2))[-1].strip()
            return left, right
    return None


def relation_trace(row: dict) -> str:
    facts, query = [], None
    for part in statements(row["question"]):
        pair = relation_pair(part, QUERY_PATTERNS)
        if pair:
            query = pair
            continue
        pair = relation_pair(part, REL_PATTERNS)
        if pair:
            facts.append((pair[0], pair[1], part))
    if query is None or not facts:
        raise ValueError(f"cannot parse size scene {row['id']}: {row['question']}")
    start, target = query
    graph: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    for left, right, text in facts:
        graph[left].append((right, text))

    def path(src: str, dst: str) -> list[str] | None:
        todo: list[tuple[str, list[str]]] = [(src, [])]
        seen = {src}
        for node, used in todo:
            if node == dst:
                return used
            for nxt, fact in graph[node]:
                if nxt not in seen:
                    seen.add(nxt)
                    todo.append((nxt, used + [fact]))
        return None

    forward, reverse = path(start, target), path(target, start)
    predicted = "是" if forward else ("否" if reverse else "无法确定")
    if predicted != row["answer"]:
        raise ValueError(f"size oracle mismatch {row['id']}: parsed={predicted} gold={row['answer']}")
    if forward:
        if len(forward) == 1:
            rationale = f"{forward[0]}所以可以确定{start}比{target}大"
        else:
            rationale = "；".join(forward) + f"，所以可以确定{start}比{target}大"
    elif reverse:
        rationale = "；".join(reverse) + f"，所以{target}比{start}大，{start}不比{target}大"
    else:
        rationale = f"已知关系没有说明{start}和{target}谁更大，无法确定"
    return answer_text(row, rationale)


LOCATION_POS = re.compile(r"^([^\s，,。！？?]+)在([^\s，,。！？?]+)$")
LOCATION_NEG = re.compile(r"^([^\s，,。！？?]+)不在([^\s，,。！？?]+)$")
LOCATION_EITHER = re.compile(r"^([^\s，,。！？?]+)(?:只能)?在([^\s，,。！？?]+)或([^\s，,。！？?]+)$")
LOCATION_QUERY = re.compile(r"([^\s，,。！？?]+)在([^\s，,。！？?]+)吗$")


def information_trace(row: dict) -> str:
    person = location = None
    for part in statements(row["question"]):
        match = LOCATION_QUERY.search(part)
        if match:
            person, location = match.group(1), match.group(2)
            break
    if not person:
        raise ValueError(f"cannot parse information query {row['id']}: {row['question']}")
    positive: list[tuple[str, str]] = []
    negative: list[tuple[str, str]] = []
    alternatives: list[tuple[str, str, str]] = []
    for part in statements(row["question"]):
        if LOCATION_QUERY.search(part):
            continue
        part = re.split(r"[：:]", part)[-1].strip()
        match = LOCATION_EITHER.fullmatch(part)
        if match:
            alternatives.append(match.groups())
            continue
        match = LOCATION_NEG.fullmatch(part)
        if match:
            negative.append(match.groups())
            continue
        match = LOCATION_POS.fullmatch(part)
        if match:
            positive.append(match.groups())

    exact = [place for who, place in positive if who == person]
    excluded = [place for who, place in negative if who == person]
    choices = [(left, right) for who, left, right in alternatives if who == person]
    if exact:
        predicted = "是" if location in exact else "否"
        if predicted == "是":
            rationale = f"已知{person}在{location}，所以答案是是"
        else:
            rationale = f"已知{person}在{exact[0]}，每人只能在一个地方，所以不在{location}"
    elif location in excluded:
        predicted = "否"
        rationale = f"已知{person}不在{location}"
    elif choices and any(location not in options for options in choices):
        predicted = "否"
        options = choices[0]
        rationale = f"已知{person}在{options[0]}或{options[1]}，所以不在{location}"
    else:
        predicted = "无法确定"
        if choices:
            options = choices[0]
            rationale = f"已知{person}在{options[0]}或{options[1]}，但没有说明具体是哪一个，无法确定是否在{location}"
        elif excluded:
            rationale = f"只知道{person}不在{excluded[0]}，没有说明{person}具体在哪里，无法确定是否在{location}"
        elif exact:
            rationale = f"已知{person}在{exact[0]}，但这条事实不能支持所问地点"
        else:
            rationale = f"题目没有提供{person}的地点信息，无法确定是否在{location}"
    if predicted != row["answer"]:
        raise ValueError(f"information oracle mismatch {row['id']}: parsed={predicted} gold={row['answer']}")
    return answer_text(row, rationale)


def numeric_trace(row: dict) -> str:
    values = re.findall(r"\d+", row["question"])
    if len(values) != 2:
        raise ValueError(f"cannot parse numeric question {row['id']}: {row['question']}")
    left, right = map(int, values)
    if left > right:
        relation = "大于"
        unequal = True
    elif left < right:
        relation = "小于"
        unequal = True
    else:
        relation = "等于"
        unequal = False
    if "大于" in row["question"] or "大吗" in row["question"]:
        truth = left > right
    elif "小于" in row["question"] or "小吗" in row["question"]:
        truth = left < right
    elif "不相等" in row["question"] or "不是一样大" in row["question"]:
        truth = unequal
    elif "相等" in row["question"] or "一样大" in row["question"]:
        truth = not unequal
    else:
        raise ValueError(f"unknown numeric relation {row['id']}: {row['question']}")
    predicted = "是" if truth else "否"
    if predicted != row["answer"]:
        raise ValueError(f"numeric oracle mismatch {row['id']}: parsed={predicted} gold={row['answer']}")
    rationale = f"{left}{relation}{right}，所以这个数值比较的结果是{predicted}"
    return answer_text(row, rationale)


def main() -> None:
    numeric_rows = read(NUMERIC)
    all_joint = read(BABI_JOINT)
    numeric_ids = {row["id"] for row in numeric_rows if row.get("category", "").startswith("number-")}
    out_rows, stats = [], collections.Counter()
    for source_row in all_joint:
        row = dict(source_row)
        target = row["messages"][1]["content"]
        if row["id"] in numeric_ids:
            row["messages"] = [dict(m) for m in row["messages"]]
            row["messages"][1]["content"] = numeric_trace(row)
            stats["numeric-grounded"] += 1
        elif row.get("source", "").startswith("Facebook Research bAbI"):
            # bAbI already carries source-grounded support text and remains intact.
            if "；答案：" not in target or not target.startswith("推导："):
                raise ValueError(f"bAbI proof protocol missing: {row['id']}")
            stats["babi-existing-grounded"] += 1
        elif row.get("task") == "size":
            row["messages"] = [dict(m) for m in row["messages"]]
            row["messages"][1]["content"] = relation_trace(row)
            stats["size-grounded"] += 1
        elif row.get("task") == "information":
            row["messages"] = [dict(m) for m in row["messages"]]
            row["messages"][1]["content"] = information_trace(row)
            stats["information-grounded"] += 1
        else:
            raise ValueError(f"unexpected training task {row.get('task')}: {row['id']}")
        if row["messages"][0]["content"] != row["question"]:
            raise ValueError(f"model input changed: {row['id']}")
        if len(row["messages"][1]["content"]) > 220:
            raise ValueError(f"grounded target too long: {row['id']}")
        out_rows.append(row)
    if len({row["id"] for row in out_rows}) != len(out_rows):
        raise ValueError("duplicate IDs in grounded joint corpus")
    OUT.mkdir(parents=True, exist_ok=True)
    train_path = OUT / "train.jsonl"
    write(train_path, out_rows)
    manifest = {
        "schema": "grounded-numeric-babi-joint-v2",
        "purpose": "improve fact/number-conditioned answer supervision while replaying both prior task families",
        "source_sha256": {"numeric_v4_train": sha(NUMERIC), "previous_joint_train": sha(BABI_JOINT)},
        "training_sha256": sha(train_path),
        "rows": len(out_rows),
        "transformation_counts": dict(stats),
        "categories": dict(sorted(collections.Counter(row["category"] for row in out_rows).items())),
        "input_questions_unchanged": True,
        "answer_labels_independently_recomputed_from_input_facts_or_integer_values": True,
        "all_rows_match_existing_gold": True,
        "target_format": "single-line 推导：evidence；答案：label。",
        "rule_usage": "offline target construction/audit only; no inference-time solver, router, lookup, or answer repair",
        "max_context": 4096,
        "holdout_not_read": True,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
