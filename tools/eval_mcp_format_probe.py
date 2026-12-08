#!/usr/bin/env python3
"""Held-out probe for MCP protocol rows and user-specified output formats.

- select rows: generate the call, then compare tool name and arguments exactly.
- read/error rows: exact match of the answer text.
- format rows: exact match of the instructed output (JSON/kv/template/list/table/limit).

Prompts use the same framing as training: BOS + persona + 问：<user>\\n答：.
Greedy decoding, no repetition penalty (capability measurement, not serving).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch_gpt as tg  # noqa: E402

PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def prompt_ids(enc, prefix: str, user: str) -> list[int]:
    return [tg.BOS] + enc.encode(prefix) + enc.encode("问：") + enc.encode(user + "\n") + enc.encode("答：")


def parse_call(text: str):
    body = text.strip()
    if body.startswith("调用："):
        body = body[len("调用："):]
    start = body.find("{")
    if start < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(body[start:])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def score(family: str, expected: str, pred: str) -> bool:
    if family == "select":
        want = parse_call(expected)
        got = parse_call(pred)
        return want is not None and got == want
    if family == "json":
        # Parse-based: whitespace/key order are irrelevant for JSON output.
        try:
            want = json.loads(expected)
            got = json.loads(pred.strip())
            return want == got
        except (json.JSONDecodeError, ValueError):
            return False
    if family in ("kv", "template"):
        squash = lambda s: "".join(s.split())
        return squash(pred) == squash(expected)
    return pred.strip() == expected.strip()


def run(model, enc, rows: list[dict], limit: int, device, prefix: str) -> dict:
    prompts = [prompt_ids(enc, prefix, row["messages"][0]["content"]) for row in rows]
    nl = enc.ids.get("\n", -1)
    outs = tg.generate_batch(model, enc, prompts, limit, {nl}, device, batch_size=64)
    per = {}
    for row, out, prompt in zip(rows, outs, prompts):
        pred = enc.decode(out[len(prompt):]).strip()
        fam = row["metadata"]["family"]
        ok = score(fam, row["messages"][-1]["content"], pred)
        slot = per.setdefault(fam, {"rows": 0, "correct": 0, "examples": []})
        slot["rows"] += 1
        slot["correct"] += int(ok)
        if not ok and len(slot["examples"]) < 5:
            slot["examples"].append({"gold": row["messages"][-1]["content"][:80],
                                     "pred": pred[:80]})
    for slot in per.values():
        slot["accuracy"] = round(slot["correct"] / slot["rows"], 4) if slot["rows"] else 0.0
    return per


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--mcp", required=True)
    ap.add_argument("--format", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tools", default="", help="unused; kept for launch-script symmetry")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()

    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PREFIX.format(**persona)
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    enc = tg.Encoder(vocab)

    mcp_rows = load_rows(Path(args.mcp))
    fmt_rows = load_rows(Path(args.format))
    report = {
        "mcp": run(model, enc, mcp_rows, 160, args.device, prefix),
        "format": run(model, enc, fmt_rows, 96, args.device, prefix),
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
