#!/usr/bin/env python3
"""Freeze unique, tagged six-capability replay; standard-library only.

The corpus is replay, not new rule coverage. Each capability is a deterministic
SHA256-rank sample, with no duplicated dialogue and at most two training cycles.
Evaluation exclusion compares the first task question and full conversations.
No truncation, unknown-character replacement, oversampling, or overwrite occurs.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import heapq
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAGS = {"math": "【解题】", "reasoning": "【推理】", "chat": "【对话】",
        "essay": "【作文】", "tools": "【工具】", "cot": "【推导】"}
QUOTAS = {"math": 32000, "reasoning": 40000, "chat": 40000,
          "essay": 8000, "tools": 40000, "cot": 32000}
CONSUMPTION = {"math": 32000, "reasoning": 40000, "chat": 40000,
               "essay": 8000, "tools": 40000, "cot": 32000}
PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def strip_tag(text):
    for tag in TAGS.values():
        if text.startswith(tag):
            return text[len(tag):]
    return text


def question_hash(text):
    return hashlib.sha256(strip_tag(text).encode("utf-8")).hexdigest()


def dialogue_hash(messages):
    normalized = [{"role": m["role"], "content": strip_tag(m["content"]) if m["role"] == "user" else m["content"]}
                  for m in messages]
    return hashlib.sha256(dumps(normalized).encode("utf-8")).hexdigest()


def tag_messages(messages, capability):
    copied = [dict(m) for m in messages]
    for message in copied:
        if message["role"] == "user":
            message["content"] = TAGS[capability] + strip_tag(message["content"])
            break
    return copied


def iter_rows(path):
    with Path(path).open(encoding="utf-8-sig") as handle:
        for line_no, line in enumerate(handle, 1):
            if line.strip():
                try:
                    yield line_no, json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"invalid JSON: {path}:{line_no}") from exc


def length_summary(lengths):
    ordered = sorted(lengths)
    return {"min": ordered[0], "mean": sum(ordered) / len(ordered),
            "p50": ordered[math.ceil(len(ordered) * .5) - 1],
            "p95": ordered[math.ceil(len(ordered) * .95) - 1], "max": ordered[-1]}


def load_vocabulary(path, *, json_format=False):
    text = Path(path).read_text(encoding="utf-8-sig")
    if not json_format:
        return set(text)
    value = json.loads(text)
    chars = value["vocabulary"] if isinstance(value, dict) else value
    if not isinstance(chars, (str, list)) or any(not isinstance(c, str) or len(c) != 1 for c in chars):
        raise ValueError("vocabulary must be a string or list of single characters")
    return set(chars)


def build_replay(sources, eval_paths, out, vocab, prefix, *, quotas=None,
                 minimums=None, consumption=None, max_seq=1024, seed=42, input_metadata=None,
                 raw_essay_sources=()):
    default_quotas = quotas is None
    quotas = dict(QUOTAS if quotas is None else quotas)
    minimums = ({**quotas, "essay": 4000} if default_quotas else dict(quotas)) if minimums is None else dict(minimums)
    consumption = dict(CONSUMPTION if consumption is None else consumption)
    out = Path(out)
    if out.exists():
        raise FileExistsError(f"refusing overwrite: {out}")
    if set(quotas) != set(consumption) or any(c not in TAGS for c in quotas):
        raise ValueError("quotas and consumption must name the same known capabilities")
    if any(n <= 0 for n in quotas.values()) or any(n <= 0 for n in consumption.values()):
        raise ValueError("quotas and consumption must be positive")
    if set(minimums) != set(quotas) or any(minimums[c] <= 0 or minimums[c] > quotas[c] for c in quotas):
        raise ValueError("minimum inventories must be positive and at most quotas")
    for cap, n in minimums.items():
        if consumption[cap] / n > 2:
            raise ValueError(f"exposure exceeds two cycles: {cap}")
    missing_prefix = set(prefix + "问：答：\n") - vocab
    if missing_prefix:
        raise ValueError(f"prefix/labels have OOV: {sorted(missing_prefix)!r}")

    eval_questions, eval_dialogues, eval_metadata = set(), set(), []
    for path in eval_paths:
        count = 0
        for _, row in iter_rows(path):
            messages = row["messages"]
            eval_dialogues.add(dialogue_hash(messages))
            eval_questions.add(question_hash(next(m["content"] for m in messages if m["role"] == "user")))
            count += 1
        eval_metadata.append({"path": str(Path(path).resolve()), "sha256": sha256_file(path), "rows": count})

    stats = {c: {"source_rows": 0, "eligible_unique_rows": 0, "excluded": Counter(), "oov_characters": Counter()} for c in quotas}
    heaps = {c: [] for c in quotas}
    seen = set()
    source_metadata = []
    inputs = [(path, "dialogue-jsonl") for path in sources] + [(path, "raw-bnu-essay") for path in raw_essay_sources]
    for source_index, (path, source_format) in enumerate(inputs):
        source_rows = 0
        for line_no, original_raw in iter_rows(path):
            source_rows += 1
            raw = original_raw
            if source_format == "raw-bnu-essay":
                title, content = raw.get("title"), raw.get("content")
                if not isinstance(title, str) or not isinstance(content, str):
                    raise ValueError(f"invalid raw essay: {path}:{line_no}")
                raw = {"capability": "essay", "category": "essay",
                       "messages": [{"role": "user", "content": f"请以《{title.strip()}》为题写一篇作文。"},
                                    {"role": "assistant", "content": content.strip()}]}
            cap = raw.get("capability")
            if cap not in quotas:
                continue
            st = stats[cap]
            st["source_rows"] += 1
            original = raw.get("messages", [])
            if (not original or len(original) % 2 or
                any(m.get("role") != ("user" if i % 2 == 0 else "assistant") or
                    not isinstance(m.get("content"), str) or not m["content"]
                    for i, m in enumerate(original))):
                st["excluded"]["invalid_messages"] += 1
                continue
            digest = dialogue_hash(original)
            if digest in seen:
                st["excluded"]["duplicate_dialogue"] += 1
                continue
            seen.add(digest)
            if digest in eval_dialogues:
                st["excluded"]["eval_dialogue_overlap"] += 1
                continue
            if question_hash(original[0]["content"]) in eval_questions:
                st["excluded"]["eval_question_overlap"] += 1
                continue
            messages = tag_messages(original, cap)
            text = "".join(m["content"] for m in messages)
            missing = set(text) - vocab
            if missing:
                st["excluded"]["oov"] += 1
                st["oov_characters"].update(missing)
                continue
            # BOS + persona + each two-character role label, content and LF + EOS.
            seq_len = 2 + len(prefix) + sum(len(m["content"]) + 3 for m in messages)
            if seq_len > max_seq:
                st["excluded"]["context"] += 1
                continue
            st["eligible_unique_rows"] += 1
            rank = int(hashlib.sha256(f"{seed}:{digest}".encode()).hexdigest(), 16)
            row = {"id": f"replay-{digest}", "capability": cap,
                   "category": raw.get("category", cap), "messages": messages}
            provenance = {"id": row["id"], "dialogue_sha256": digest,
                          "source_index": source_index, "source_line": line_no,
                          "source_id": raw.get("id"),
                          "source_row_sha256": hashlib.sha256(dumps(original_raw).encode()).hexdigest(),
                          "transformation": ("raw title/content to original BNU training prompt; strip surrounding whitespace; " if source_format == "raw-bnu-essay" else "") + "normalize task tag on first user message only"}
            entry = (-rank, digest, row, provenance, seq_len, len(text))
            heap = heaps[cap]
            if len(heap) < quotas[cap]:
                heapq.heappush(heap, entry)
            elif rank < -heap[0][0]:
                heapq.heapreplace(heap, entry)
        source_metadata.append({"path": str(Path(path).resolve()), "format": source_format, "sha256": sha256_file(path), "rows": source_rows})
        print(f"scanned={path} rows={source_rows} eligible=" + dumps({c: stats[c]["eligible_unique_rows"] for c in quotas}), flush=True)

    short = {c: {"required": minimums[c], "available": len(heaps[c])} for c in quotas if len(heaps[c]) < minimums[c]}
    if short:
        raise ValueError("insufficient unique replay inventory: " + dumps(short) + "; audit=" + dumps(stats))

    # No output is created until every inventory gate has passed.
    out.mkdir(parents=True)
    files, capabilities, total_content = {}, {}, 0
    with (out / "train.jsonl").open("w", encoding="utf-8", newline="\n") as combined, (out / "provenance.jsonl").open("w", encoding="utf-8", newline="\n") as origins:
        for cap, heap in heaps.items():
            selected = sorted(heap, key=lambda item: (-item[0], item[1]))
            lengths, chars = [], 0
            with (out / f"{cap}.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
                for _, _, row, provenance, seq_len, content_len in selected:
                    line = dumps(row) + "\n"
                    handle.write(line)
                    combined.write(line)
                    origins.write(dumps(provenance) + "\n")
                    lengths.append(seq_len)
                    chars += content_len
            capabilities[cap] = {**stats[cap], "unique_rows": len(selected),
                                 "planned_consumption": consumption[cap],
                                 "expected_exposure": consumption[cap] / len(selected),
                                 "maximum_row_uses": math.ceil(consumption[cap] / len(selected)),
                                 "unique_content_tokens": chars,
                                 "encoded_sequence_lengths": length_summary(lengths)}
            total_content += chars
    for path in sorted(out.glob("*.jsonl")):
        files[path.name] = {"sha256": sha256_file(path), "bytes": path.stat().st_size}
    manifest = {"version": "units-contract-replay-v1", "deployment": False,
                "seed": seed, "max_seq": max_seq, "sources": source_metadata,
                "evaluation_exclusions": eval_metadata, "capabilities": capabilities,
                "unique_rows": sum(len(heap) for heap in heaps.values()), "unique_content_tokens": total_content,
                "content_token_definition": "characters in selected messages including task tags; excludes persona, role labels, BOS/EOS and repeated exposure",
                "sampling": "lowest SHA256(seed:tag-stripped dialogue hash), unique globally; first source owns duplicate",
                "tag_contract": "task tag on first user message only, matching run1 mixed corpus",
                "eval_exclusion": "full tag-stripped dialogues and first-user task questions, across all six complete generalization files; shared later tool results/followups are not task identities",
                "input_metadata": input_metadata or {}, "files": files}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--source", type=Path, action="append", help="ordered JSONL sources; first source owns duplicate")
    parser.add_argument("--raw-essay-source", type=Path, action="append", default=[], help="original BNU title/content JSONL; fallback after dialogue sources")
    parser.add_argument("--eval-dir", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "data/units-contract-replay-v1")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--vocab", type=Path, help="character vocabulary text")
    group.add_argument("--vocab-json", type=Path, help="JSON list or checkpoint containing vocabulary")
    parser.add_argument("--persona", type=Path)
    parser.add_argument("--max-seq", type=int, default=1024)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    vocab_path = args.vocab_json or args.vocab
    vocab = load_vocabulary(vocab_path, json_format=bool(args.vocab_json))
    persona_path = args.persona or args.source_root / "data/persona/rabbit.json"
    persona = json.loads(persona_path.read_text(encoding="utf-8-sig"))
    eval_dir = args.eval_dir or args.source_root / "data/generalization-7m/v1"
    result = build_replay(args.source or [args.source_root / "data/twohour-chain-notags-v1/train.jsonl"],
                          [eval_dir / f"{cap}.generalization.jsonl" for cap in TAGS],
                          args.out, vocab, PREFIX.format(**persona), max_seq=args.max_seq, seed=args.seed,
                          raw_essay_sources=args.raw_essay_source,
                          input_metadata={"vocabulary": {"path": str(vocab_path.resolve()), "sha256": sha256_file(vocab_path), "characters": len(vocab)},
                                          "persona": {"path": str(persona_path.resolve()), "sha256": sha256_file(persona_path)},
                                          "builder_sha256": sha256_file(__file__)})
    print(dumps({"unique_rows": result["unique_rows"], "unique_content_tokens": result["unique_content_tokens"], "out": str(args.out)}))


if __name__ == "__main__":
    main()
