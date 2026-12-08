#!/usr/bin/env python3
"""Freeze repaired natural training/replay data. Offline only; never trains."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import copy
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import random
import re

from audit_replay_v1 import row_length
from trial_natural_chat_tools import (CALL_PREFIX, execute_tool, final_matches_result,
                                    parse_tool_call, validate_arguments)

ROOT = Path(__file__).resolve().parents[1]
CAPS = ("math", "reasoning", "chat", "essay", "tools", "cot")
TOOLS = ("add", "multiply", "get_time")
DIRECT = "请直接作答，不调用工具。"
TAG = re.compile(r"^【[^】]{1,10}】")
PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"
ARITHMETIC_QUESTIONS = (
    "请计算{a}{op}{b}。", "帮我算一下{a}{op}{b}。", "{a}{op}{b}等于多少？",
    "麻烦算算{a}{op}{b}。", "请帮忙计算 {a} {op} {b}。", "算一下{a}{op}{b}是多少。",
    "我想知道{a}{op}{b}的结果。", "{a}{symbol}{b}是多少？",
    "帮忙算出{a}{op}{b}的结果。", "请问{a}{op}{b}是多少？",
    "可以帮我计算{a}{op}{b}吗？", "计算一下：{a}{symbol}{b}。",
)
TIME_QUESTIONS = (
    "麻烦报一下当前时间。", "我想知道此时的准确时间。", "请查询现在的时间。",
    "帮我查看一下现在的日期和时间。", "可以告诉我现在的具体时间吗？",
    "请报出当前的日期和时间。", "查一下此刻的准确时间。", "给我看看现在的时间。",
    "我需要当前时间，请帮忙查询。", "请提供此时的日期和时间。",
    "帮我报一下当前时间。", "麻烦查看当前的时间。",
)


def packed(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def message_key(row: dict) -> str:
    return digest(packed(row["messages"]).encode())


def normalized(text: str) -> str:
    return re.sub(r"\s+", "", text)


def clean_row(original: dict) -> tuple[dict, list[str]]:
    row = copy.deepcopy(original)
    messages = row.get("messages")
    if not messages or len(messages) % 2:
        raise ValueError("invalid_dialogue")
    changes = []
    for i, message in enumerate(messages):
        if message.get("role") != ("assistant" if i % 2 else "user"):
            raise ValueError("invalid_role")
        if not isinstance(message.get("content"), str) or not message["content"].strip():
            raise ValueError("empty_content")
        if i % 2 == 0:
            stripped = TAG.sub("", message["content"], count=1)
            if stripped != message["content"]:
                changes.append("strip_user_tag")
                message["content"] = stripped
    if row.get("capability") not in CAPS:
        raise ValueError("invalid_capability")
    has_calls = any(m["role"] == "assistant" and m["content"].startswith("调用") for m in messages)
    direct_arithmetic = any(re.search(r"\d+\s*(?:加(?:上)?|乘(?:以)?|[+×*])\s*\d+", m["content"])
                            for m in messages if m["role"] == "user")
    if ((row["capability"] == "math" or direct_arithmetic) and not has_calls
            and not messages[0]["content"].startswith(DIRECT)):
        messages[0]["content"] = DIRECT + messages[0]["content"]
        changes.append("explicit_direct_math_instruction" if row["capability"] == "math"
                       else "explicit_direct_arithmetic_instruction")
    for i, message in enumerate(messages):
        if message["role"] != "assistant" or not message["content"].startswith("调用"):
            continue
        call, error = parse_tool_call(message["content"])
        if error:
            raise ValueError("invalid_call:" + error)
        if call["name"] == "mul":
            call["name"] = "multiply"
            changes.append("mul_to_multiply")
        validate_arguments(call["name"], call["arguments"])
        if i + 2 >= len(messages) or not messages[i + 1]["content"].startswith("结果："):
            raise ValueError("missing_tool_result_or_final")
        result = messages[i + 1]["content"][3:]
        if call["name"] in ("add", "multiply") and result != execute_tool(call):
            raise ValueError("arithmetic_result_mismatch")
        # Never manufacture a date/time for the incompatible old synthetic clock.
        if call["name"] == "get_time" and not re.fullmatch(
                r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} [^\r\n]+", result):
            raise ValueError("legacy_time_format")
        if not final_matches_result(call["name"], call["arguments"], result, messages[i + 2]["content"]):
            raise ValueError("final_result_mismatch")
        canonical = CALL_PREFIX + json.dumps(call, ensure_ascii=False, separators=(",", ":"))
        if message["content"] != canonical:
            message["content"] = canonical
            changes.append("canonical_call_json")
    if row.get("tool") == "mul":
        row["tool"] = "multiply"
    if "question" in row and row["question"] != messages[0]["content"]:
        row["question"] = messages[0]["content"]
    return row, changes


def audit_actions(rows: list[dict]) -> dict:
    actions, calls = defaultdict(set), defaultdict(set)
    first, later, caps, supervised = Counter(), Counter(), Counter(), 0
    for row in rows:
        caps[row.get("capability")] += 1
        messages = row["messages"]
        for i, message in enumerate(messages):
            if message["role"] != "assistant":
                continue
            supervised += len(message["content"]) + 1
            history = packed([(m["role"], normalized(m["content"])) for m in messages[:i]])
            call, error = parse_tool_call(message["content"])
            mode = "tool" if message["content"].startswith("调用") else "direct"
            actions[history].add(mode)
            if mode == "tool":
                label = "INVALID" if error else call["name"]
                (first if i == 1 else later)[label] += 1
                calls[history].add(packed(call) if not error else "INVALID")
    conflicts = [k for k, values in actions.items() if len(values) > 1]
    parameter_conflicts = [k for k, values in calls.items() if len(values) > 1]
    return {"rows": len(rows), "unique_messages": len({message_key(r) for r in rows}),
            "per_capability": dict(sorted(caps.items())),
            "first_turn_calls": dict(sorted(first.items())),
            "followup_calls": dict(sorted(later.items())),
            "action_conflicts": len(conflicts), "call_conflicts": len(parameter_conflicts),
            "conflict_examples": conflicts[:5], "call_conflict_examples": parameter_conflicts[:5],
            "supervised_character_tokens_including_newlines_and_eos": supervised + len(rows)}


def make_first_turn_rows(per_tool: int, seed: str) -> list[dict]:
    if per_tool < 0:
        raise ValueError("per_tool must be nonnegative")
    rng = random.Random(seed)
    rows, seen = [], set()
    for name in TOOLS:
        count, attempts = 0, 0
        while count < per_tool:
            attempts += 1
            if attempts > max(1000, per_tool * 100):
                raise ValueError("unable to generate enough unique rows")
            width = count % 4 + 1
            if name == "get_time":
                arguments = {}
                text = TIME_QUESTIONS[count % len(TIME_QUESTIONS)]
                stamp = datetime(2026, 1, 1) + timedelta(seconds=rng.randrange(365 * 24 * 3600))
                result = stamp.strftime("%Y-%m-%d %H:%M:%S CST")
                final = "现在是" + result + "。"
            else:
                low, high = (0, 9) if width == 1 else (10 ** (width - 1), 10 ** width - 1)
                arguments = {"a": rng.randint(low, high), "b": rng.randint(low, high)}
                a, b = arguments["a"], arguments["b"]
                op, symbol = ("加", "+") if name == "add" else ("乘", "×")
                # Template choice is independent of width, including mixed wording.
                text = rng.choice(ARITHMETIC_QUESTIONS).format(a=a, b=b, op=op, symbol=symbol)
                result = execute_tool({"name": name, "arguments": arguments})
                final = f"{a}{op}{b}等于{result}。"
            row = {"id": f"generated:{seed}:{name}:{count}", "capability": "tools",
                   "task": "natural-first-tool", "source": "project-original",
                   "license": "project-original", "generated": True,
                   "operand_digits": None if name == "get_time" else width,
                   "messages": [{"role": "user", "content": text},
                                {"role": "assistant", "content": CALL_PREFIX + json.dumps(
                                    {"name": name, "arguments": arguments}, ensure_ascii=False, separators=(",", ":"))},
                                {"role": "user", "content": "结果：" + result},
                                {"role": "assistant", "content": final}]}
            key = message_key(row)
            if key in seen:
                continue
            clean_row(row)  # Independent result/argument/format checks before acceptance.
            seen.add(key)
            rows.append(row)
            count += 1
    return rows


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]):
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def build_dataset(train_path: Path, replay_path: Path, suite_path: Path, out_dir: Path,
                  supplement_per_tool: int = 3000, replay_per_cap: int = 4000,
                  vocab_path: Path | None = None, persona_path: Path | None = None) -> dict:
    if out_dir.exists():
        raise ValueError(f"exists: {out_dir}")
    if supplement_per_tool < 0 or replay_per_cap <= 0:
        raise ValueError("invalid sample count")
    vocab_path = vocab_path or ROOT / "data/vocab/unified-v1/vocabulary.txt"
    persona_path = persona_path or ROOT / "data/persona/rabbit.json"
    source_paths = (train_path, replay_path, suite_path, vocab_path, persona_path,
                    Path(__file__), Path(__file__).with_name("trial_natural_chat_tools.py"),
                    Path(__file__).with_name("audit_replay_v1.py"))
    sources = {str(p): digest(p.read_bytes()) for p in source_paths}
    raw_train, raw_replay = load_rows(train_path), load_rows(replay_path)
    suite = json.loads(suite_path.read_text(encoding="utf-8"))
    excluded = {normalized(item["text"]) for item in suite["tools"]}
    quarantine, ledger, transformed = [], [], Counter()

    def repair(rows, source):
        kept, keys = [], set()
        for line, original in enumerate(rows, 1):
            entry = {"source": str(source), "line": line, "before": message_key(original)}
            try:
                row, changes = clean_row(original)
                if row["messages"][1]["content"].startswith(CALL_PREFIX) and normalized(
                        row["messages"][0]["content"]) in excluded:
                    raise ValueError("opened_tool_dev_prompt")
                key = message_key(row)
                if key in keys:
                    raise ValueError("duplicate_messages")
                keys.add(key)
                kept.append(row)
                transformed.update(changes)
                entry.update(outcome="kept", after=key, changes=changes)
            except ValueError as exc:
                reason = str(exc)
                entry.update(outcome="quarantined", reason=reason)
                quarantine.append({**entry, "row": original})
            ledger.append(entry)
        return kept

    # Replay has priority so each capability stays available at its previous count.
    replay = repair(raw_replay, replay_path)
    replay_counts = Counter(r["capability"] for r in replay)
    if any(replay_counts[c] != replay_per_cap for c in CAPS if c != "tools"):
        raise ValueError(f"non-tool replay count changed: {replay_counts}")
    if replay_counts["tools"] > replay_per_cap:
        raise ValueError("too many tool replay rows")
    used = {message_key(r) for r in replay}
    # Both are training streams. Removing shared essay/chat rows here would
    # silently change the existing capability proportions. Count the overlap
    # explicitly instead; only newly generated content must avoid both streams.
    train = repair(raw_train, train_path)
    used.update(message_key(r) for r in train)
    before_supplement = audit_actions(train)
    # Distinct deterministic streams for replay repair and train supplementation.
    first_counts = Counter(audit_actions(replay)["first_turn_calls"])
    missing = replay_per_cap - replay_counts["tools"]
    candidates = make_first_turn_rows(max(missing + len(excluded), 16), "replay-fill-20261203")
    pools = {name: iter([r for r in candidates if json.loads(r["messages"][1]["content"][3:])["name"] == name])
             for name in TOOLS}
    generated_replay = []
    while len(generated_replay) < missing:
        name = min(TOOLS, key=lambda tool: first_counts[tool])
        row = next(pools[name])
        key = message_key(row)
        if key in used or normalized(row["messages"][0]["content"]) in excluded:
            continue
        used.add(key)
        first_counts[name] += 1
        generated_replay.append(row)
    replay.extend(generated_replay)
    generated_train, new_counts = [], Counter()
    for row in make_first_turn_rows(supplement_per_tool + len(excluded) + 64, "train-supplement-20261203"):
        name = json.loads(row["messages"][1]["content"][3:])["name"]
        key = message_key(row)
        if (new_counts[name] >= supplement_per_tool or key in used
                or normalized(row["messages"][0]["content"]) in excluded):
            continue
        used.add(key)
        generated_train.append(row)
        new_counts[name] += 1
    if any(new_counts[name] != supplement_per_tool for name in TOOLS):
        raise ValueError(f"not enough supplemental rows: {new_counts}")
    train.extend(generated_train)
    combined = train + replay
    audit = audit_actions(combined)
    if audit["action_conflicts"] or audit["call_conflicts"]:
        raise ValueError(f"unresolved conflicts: {audit['conflict_examples']} {audit['call_conflict_examples']}")
    overlap = len({message_key(r) for r in train} & {message_key(r) for r in replay})
    dev_overlap = sum(r["messages"][1]["content"].startswith(CALL_PREFIX)
                      and normalized(r["messages"][0]["content"]) in excluded for r in combined)
    if dev_overlap:
        raise ValueError("opened tool dev prompt remains")
    vocab = set(vocab_path.read_text(encoding="utf-8"))
    prefix = PREFIX.format(**json.loads(persona_path.read_text(encoding="utf-8")))
    oov, max_length = set(), 0
    for row in combined:
        length = row_length(row, prefix)
        max_length = max(max_length, length)
        for message in row["messages"]:
            oov.update(set(message["content"]) - vocab)
            if TAG.match(message["content"]):
                raise ValueError("capability tag remains")
        clean_row(row)
    oov.update(set(prefix + "问：答：\n") - vocab)
    if max_length > 1024 or oov:
        raise ValueError(f"length/vocab failure: max={max_length} oov={''.join(sorted(oov))}")
    if {str(p): digest(p.read_bytes()) for p in source_paths} != sources:
        raise ValueError("input changed during preparation")
    report = {"version": "natural-chat-tools-clean-v2", "deployment": False,
              "training_authorized": False, "training_ready": False,
              "seed": "20261203", "sources": sources, "transformations": dict(transformed),
              "policy": {"math": DIRECT, "tool_alias": {"mul": "multiply"},
                         "supported_tools": TOOLS, "time_result": "YYYY-MM-DD HH:MM:SS ZONE",
                         "free_text_variations": "not automatically labeled as contradictory",
                         "unsupported_tools": "quarantined; not silently renamed",
                         "existing_train_replay_overlap": "preserved to retain essay/chat proportions; counted once in unique content",
                         "legacy_time": "quarantined; no invented conversion"},
              "before": audit_actions(raw_train + raw_replay),
              "train_before_supplement": before_supplement,
              "train": audit_actions(train), "replay": audit_actions(replay), "audit": audit,
              "supplement_train": dict(new_counts), "supplement_replay": len(generated_replay),
              "quarantine_reasons": dict(Counter(r["reason"] for r in quarantine)),
              "max_sequence_character_tokens": max_length, "oov_chars": "",
              "train_replay_exact_overlap": overlap,
              "opened_tool_dev_first_prompt_overlap": dev_overlap,
              "limitations": ["No training or model evaluation; data checks do not prove capability.",
                              "No audit of all mathematical/reasoning ground truths or prose quality.",
                              "Corpus token scale/alignment/shortcut/retention gates still required before training.",
                              "Arithmetic direct-answer evaluation must use the explicit natural direct instruction.",
                              "Time prompts repeat with different tool results; unique rows are not unique intents."]}
    out_dir.mkdir(parents=True)
    files = {"train.jsonl": train, "replay.jsonl": replay, "supplement-first-turn.jsonl": generated_train,
             "supplement-replay.jsonl": generated_replay, "quarantine.jsonl": quarantine,
             "source-ledger.jsonl": ledger}
    for name, rows in files.items():
        write_jsonl(out_dir / name, rows)
    report["outputs"] = {name: {"sha256": digest((out_dir / name).read_bytes()), "rows": len(rows)}
                         for name, rows in files.items()}
    with (out_dir / "manifest.json").open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--train", type=Path, default=ROOT / "data/natural-chat-tools-1500-v1/train.jsonl")
    ap.add_argument("--replay", type=Path, default=ROOT / "data/multihop-six-replay-untagged-v1/replay.jsonl")
    ap.add_argument("--suite", type=Path, default=Path(__file__).with_name("trial_suite_untagged.json"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--supplement-per-tool", type=int, default=3000)
    args = ap.parse_args()
    report = build_dataset(args.train, args.replay, args.suite, args.out, args.supplement_per_tool)
    print(json.dumps({key: report[key] for key in ("outputs", "quarantine_reasons", "supplement_train",
                                                 "supplement_replay", "training_ready")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
